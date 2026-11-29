"""CrossEncoder 二次精排（可选模块）。

模型：BAAI/bge-reranker-base —— 278M 参数、中文优化、CPU 可跑（~1.1GB）。
对向量/混合检索的 Top-N 候选逐条计算 query-passage 相关性分数并重排。

设计：
- 懒加载模型，仅在用户开启"精排"时加载；
- 依赖缺失或模型不可用时抛出明确异常，由 app.py 捕获并降级为原排序；
- 批量预测，避免逐条推理。
"""

from __future__ import annotations

import threading

MODEL_NAME = "BAAI/bge-reranker-base"
MAX_LENGTH = 256  # 截断长度，词条内容已在 crawler 中限制，256 足够且更快

_model = None
_model_lock = threading.Lock()
_model_error = None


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
            from sentence_transformers import CrossEncoder
            _model = CrossEncoder(MODEL_NAME, max_length=MAX_LENGTH)
            return _model
        except Exception as exc:
            _model_error = f"精排模型加载失败: {type(exc).__name__}: {exc}"
            raise RuntimeError(_model_error)


def is_available() -> bool:
    try:
        from sentence_transformers import CrossEncoder  # noqa: F401
        return True
    except ImportError:
        return False


def rerank(query: str, candidates: list[dict], top_k: int = 20) -> list[dict]:
    """对候选词条按 query 相关性重排序，返回前 top_k 条。

    每条候选的 score 会被替换为 reranker 的原始分数（越大越相关），
    同时保留 rerank_score 字段便于前端展示。
    """
    if not candidates:
        return []
    model = _get_model()
    pairs = [(query, f"{c.get('title', '')}。{c.get('content', c.get('snippet', ''))}")
             for c in candidates]
    scores = model.predict(pairs, batch_size=16, show_progress_bar=False)
    ranked = sorted(zip(candidates, scores), key=lambda x: -float(x[1]))
    out = []
    for item, score in ranked[:top_k]:
        result = dict(item)
        result["rerank_score"] = round(float(score), 4)
        result["score"] = round(float(score), 4)
        out.append(result)
    return out
