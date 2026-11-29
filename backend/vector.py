"""向量语义检索（可选模块）。

模型：BAAI/bge-small-zh-v1.5 —— 中文优化、512 维、约 130MB、纯 CPU 可跑。
设计要点：
1. 懒加载：服务启动不加载模型，首次语义查询才加载；
2. 索引落盘为 .npy，重启后直接加载向量，不重新编码；
3. 有 faiss-cpu 时用 FAISS 索引加速，否则回退 numpy 矩阵乘法；
4. 未安装 sentence-transformers 时优雅降级（语义搜索返回明确提示）。
"""

from __future__ import annotations

import threading
from pathlib import Path

import numpy as np

DATA_DIR = Path(__file__).resolve().parent / "data"
INDEX_PATH = DATA_DIR / "vectors.npy"
FAISS_PATH = DATA_DIR / "vectors.faiss"
IDS_PATH = DATA_DIR / "vector_ids.json"
MODEL_NAME = "BAAI/bge-small-zh-v1.5"

_model = None
_model_lock = threading.Lock()
_model_error = None
_faiss_index = None
_faiss_lock = threading.Lock()


def _faiss_available() -> bool:
    try:
        import faiss  # noqa: F401
        return True
    except ImportError:
        return False


def _load_faiss(vecs: np.ndarray = None):
    """加载 FAISS 索引；vecs 提供时可在文件缺失时现场构建。"""
    global _faiss_index
    if _faiss_index is not None:
        return _faiss_index
    if not _faiss_available():
        return None
    with _faiss_lock:
        if _faiss_index is not None:
            return _faiss_index
        import faiss
        if FAISS_PATH.exists():
            _faiss_index = faiss.read_index(str(FAISS_PATH))
        elif vecs is not None:
            index = faiss.IndexFlatIP(vecs.shape[1])  # 向量已归一化，内积=余弦
            index.add(np.ascontiguousarray(vecs, dtype=np.float32))
            _faiss_index = index
        return _faiss_index


def _get_model():
    global _model, _model_error
    if _model is not None:
        return _model
    if _model_error:
        raise RuntimeError(_model_error)
    with _model_lock:
        if _model is not None:
            return _model
        try:
            from sentence_transformers import SentenceTransformer
            _model = SentenceTransformer(MODEL_NAME)
            return _model
        except Exception as exc:
            _model_error = f"模型加载失败: {type(exc).__name__}: {exc}"
            raise RuntimeError(_model_error)


def is_available() -> bool:
    try:
        import sentence_transformers  # noqa: F401
        return True
    except ImportError:
        return False


def build_index(entries: list[dict], batch_size: int = 64, force: bool = False) -> dict:
    """为词条生成向量索引。entries 需含 id/title/section/content。"""
    if not force and INDEX_PATH.exists() and IDS_PATH.exists():
        import json
        ids = json.loads(IDS_PATH.read_text(encoding="utf-8"))
        if ids == [e["id"] for e in entries]:
            return {"status": "cached", "count": len(ids)}

    model = _get_model()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    texts = [f"{e['title']}。{e['content'][:400]}" for e in entries]
    vecs = model.encode(texts, batch_size=batch_size, show_progress_bar=False,
                        normalize_embeddings=True)
    vecs = np.asarray(vecs, dtype=np.float32)
    np.save(str(INDEX_PATH), vecs)

    # FAISS 索引（可选，加速检索）
    faiss_ok = False
    if _faiss_available():
        import faiss
        index = faiss.IndexFlatIP(vecs.shape[1])
        index.add(np.ascontiguousarray(vecs, dtype=np.float32))
        faiss.write_index(index, str(FAISS_PATH))
        global _faiss_index
        _faiss_index = index
        faiss_ok = True

    import json
    IDS_PATH.write_text(json.dumps([e["id"] for e in entries]), encoding="utf-8")
    return {"status": "built", "count": len(entries), "dim": int(vecs.shape[1]),
            "faiss": faiss_ok}


def semantic_search(query: str, entries: list[dict], top_k: int = 20) -> list[dict]:
    """语义检索：返回按余弦相似度排序的词条（含 score）。"""
    if not INDEX_PATH.exists() or not IDS_PATH.exists():
        raise RuntimeError("向量索引不存在，请先运行 python vector.py --build 构建索引")

    import json
    ids = json.loads(IDS_PATH.read_text(encoding="utf-8"))
    vecs = np.load(str(INDEX_PATH))
    if len(ids) != len(entries):
        raise RuntimeError("索引与词条数量不一致，请重建索引：python vector.py --build")

    model = _get_model()
    qv = model.encode([query], normalize_embeddings=True)[0].astype(np.float32)

    index = _load_faiss(vecs)
    if index is not None:
        # FAISS: 内积检索（向量已归一化）
        scores, indices = index.search(qv.reshape(1, -1), min(top_k, len(ids)))
        pairs = [(int(i), float(s)) for i, s in zip(indices[0], scores[0]) if i >= 0]
    else:
        # 回退：numpy 矩阵乘法
        sims = vecs @ qv
        order = np.argsort(-sims)[:top_k]
        pairs = [(int(i), float(sims[i])) for i in order]

    by_id = {e["id"]: e for e in entries}
    out = []
    for i, score in pairs:
        e = by_id.get(ids[i])
        if e is None:
            continue
        out.append({**e, "semantic_score": score})
    return out


def merge_results(keyword_results: list[dict], semantic_results: list[dict],
                  alpha: float = 0.5, limit: int = 20) -> list[dict]:
    """混合检索：对两路结果做归一化加权融合（RRF 思想）。"""
    pool: dict[int, dict] = {}
    for rank, r in enumerate(keyword_results):
        pool.setdefault(r["id"], {"item": r, "kw_rank": rank + 1, "sem_rank": None})
    for rank, r in enumerate(semantic_results):
        if r["id"] in pool:
            pool[r["id"]]["sem_rank"] = rank + 1
            pool[r["id"]]["item"]["semantic_score"] = r["semantic_score"]
        else:
            pool[r["id"]] = {"item": r, "kw_rank": None, "sem_rank": rank + 1}

    k = 60.0  # RRF 常数
    for v in pool.values():
        kw = 1.0 / (k + v["kw_rank"]) if v["kw_rank"] else 0.0
        sem = 1.0 / (k + v["sem_rank"]) if v["sem_rank"] else 0.0
        v["fused"] = alpha * sem + (1 - alpha) * kw

    fused = sorted(pool.values(), key=lambda v: -v["fused"])[:limit]
    results = []
    for v in fused:
        item = v["item"]
        item["score"] = round(v["fused"] * 100, 3)
        results.append(item)
    return results


if __name__ == "__main__":
    import argparse
    import database as db

    parser = argparse.ArgumentParser(description="向量索引管理")
    parser.add_argument("--build", action="store_true", help="构建索引")
    parser.add_argument("--force", action="store_true", help="强制重建")
    parser.add_argument("--test", help="测试语义查询")
    args = parser.parse_args()

    conn = db.connect()
    rows = [dict(r) for r in conn.execute("SELECT * FROM entries").fetchall()]
    conn.close()
    print(f"词条总数: {len(rows)}")

    if args.build:
        print("开始构建向量索引（首次需下载模型 ~130MB，请耐心等待）...")
        print(build_index(rows, force=args.force))
    if args.test:
        res = semantic_search(args.test, rows, 5)
        print(f"\n语义查询[{args.test}]:")
        for r in res:
            print(f"  {r['semantic_score']:.3f}  {r['title']}")
