"""FastAPI 文档字典服务。

启动：uvicorn app:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import database as db
from crawler import crawl_site, file_to_entries
from search import search_entries, make_snippet
import vector

app = FastAPI(title="文档字典 API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_conn():
    conn = db.connect()
    db.init_db(conn)
    return conn


@app.get("/")
def root():
    return {"name": "文档字典 API", "docs": "/docs", "endpoints": [
        "/api/books", "/api/search", "/api/entry/{id}", "/api/import/url", "/api/import/file"
    ]}


@app.get("/api/books")
def books():
    conn = get_conn()
    try:
        return {"books": db.list_books(conn)}
    finally:
        conn.close()


class ImportUrlBody(BaseModel):
    url: str
    name: str = None
    description: str = ""
    max_pages: int = 200
    prefix: str = None
    replace: bool = True


@app.post("/api/import/url")
def import_url(body: ImportUrlBody):
    """从文档站 URL 导入为一本书（异步抓取，返回统计）。"""
    if not body.url.startswith("http"):
        raise HTTPException(400, "url 必须是 http(s) 地址")
    entries, errors = crawl_site(body.url, max_pages=body.max_pages,
                                 prefix=body.prefix)
    if not entries:
        raise HTTPException(400, "未抓取到任何内容：" + "; ".join(errors[:3]))
    name = body.name or urlparse_name(body.url)
    conn = get_conn()
    try:
        bid = db.upsert_book(conn, name, body.description or body.url,
                             body.url, replace=body.replace)
        n = db.insert_entries(conn, bid, entries)
        return {"book_id": bid, "name": name, "entries": n,
                "errors": errors[:10], "error_count": len(errors)}
    finally:
        conn.close()


def urlparse_name(url: str) -> str:
    from urllib.parse import urlparse
    parts = [p for p in urlparse(url).path.split("/") if p]
    return parts[-1] if parts else urlparse(url).netloc


@app.post("/api/import/file")
async def import_file(file: UploadFile = File(...), name: str = Form(None),
                      description: str = "", replace: bool = Form(True)):
    """导入本地 md/txt 文件为一本书。"""
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in (".md", ".txt", ".markdown"):
        raise HTTPException(400, "仅支持 .md / .txt 文件")
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name
    try:
        entries = file_to_entries(tmp_path, source_name=file.filename)
    finally:
        os.unlink(tmp_path)
    if not entries:
        raise HTTPException(400, "文件未解析出词条")
    conn = get_conn()
    try:
        book_name = name or Path(file.filename).stem
        bid = db.upsert_book(conn, book_name, description, file.filename, replace)
        n = db.insert_entries(conn, bid, entries)
        return {"book_id": bid, "name": book_name, "entries": n}
    finally:
        conn.close()


def _fetch_entries(book_id: int = None) -> list[dict]:
    conn = get_conn()
    try:
        sql = """SELECT e.*, b.name AS book_name FROM entries e
                 JOIN books b ON b.id=e.book_id"""
        params = []
        if book_id:
            sql += " WHERE e.book_id=?"
            params.append(book_id)
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def _format_results(rows: list[dict], q: str, semantic: bool = False) -> list[dict]:
    """统一结果格式：带高亮片段；语义模式附 similarity。"""
    keywords = [k for k in q.split() if k]
    out = []
    for r in rows:
        # search_entries 已生成 snippet；向量结果没有，需现场生成
        snippet = r.get("snippet") or make_snippet(r.get("content", ""), keywords)
        score = r.get("score", r.get("semantic_score", 0))
        item = {
            "id": r["id"], "book_id": r["book_id"],
            "book_name": r.get("book_name", ""),
            "title": r["title"], "section": r.get("section", ""),
            "url": r.get("url", ""),
            "snippet": snippet,
            "score": round(score, 4),
        }
        out.append(item)
    return out


@app.get("/api/search")
def search(q: str = Query(..., min_length=1), book_id: int = None,
           limit: int = Query(20, le=100),
           mode: str = Query("keyword", pattern="^(keyword|semantic|hybrid)$"),
           alpha: float = Query(0.5, ge=0.0, le=1.0),
           rerank: bool = False):
    """查询词条。

    mode=keyword  关键词匹配（默认，无需模型）
    mode=semantic 语义向量检索（需构建索引）
    mode=hybrid   两路融合（RRF）
    alpha=0~1     混合权重：0=全关键词，1=全语义（仅 hybrid 有效）
    rerank=true   用 CrossEncoder 二次精排（需模型，较慢）
    book_id 为空则搜索全部书。
    """
    rows = _fetch_entries(book_id)

    if mode == "keyword":
        results = _format_results(search_entries(rows, q, limit), q)
        return {"query": q, "mode": mode, "total": len(rows), "results": results}

    if not vector.is_available():
        raise HTTPException(503, "语义搜索不可用：服务端未安装 sentence-transformers")

    kw = search_entries(rows, q, max(limit * 3, 30))
    sem = vector.semantic_search(q, rows, max(limit * 3, 30))
    if mode == "semantic":
        candidates = sem[:limit]
    else:
        candidates = vector.merge_results(kw, sem, alpha=alpha, limit=max(limit * 3, 30))

    # 可选：CrossEncoder 二次精排（对前 N 个候选重排）
    reranked = False
    if rerank:
        try:
            import reranker as rk
            candidates = rk.rerank(q, candidates, top_k=limit)
            reranked = True
        except Exception as exc:
            # 精排失败不阻断查询，退回原排序
            print(f"[warn] rerank failed: {exc}")

    results = _format_results(candidates[:limit], q, semantic=True)
    return {"query": q, "mode": mode, "total": len(rows),
            "reranked": reranked, "results": results}


@app.get("/api/vector/status")
def vector_status():
    """向量模块状态：是否可用、索引是否存在。"""
    return {
        "available": vector.is_available(),
        "index_exists": vector.INDEX_PATH.exists(),
        "faiss_available": vector._faiss_available(),
        "faiss_index_exists": vector.FAISS_PATH.exists(),
        "model": vector.MODEL_NAME,
        "index_path": str(vector.INDEX_PATH),
    }


@app.post("/api/vector/build")
def vector_build(force: bool = False):
    """构建/重建向量索引。新增书籍导入后需调用。"""
    rows = _fetch_entries()
    if not rows:
        raise HTTPException(400, "词库为空")
    try:
        return vector.build_index(rows, force=force)
    except Exception as exc:
        raise HTTPException(500, str(exc))


@app.get("/api/entry/{entry_id}")
def entry(entry_id: int):
    conn = get_conn()
    try:
        row = conn.execute("""SELECT e.*, b.name AS book_name FROM entries e
                              JOIN books b ON b.id=e.book_id WHERE e.id=?""",
                           (entry_id,)).fetchone()
        if not row:
            raise HTTPException(404, "词条不存在")
        return dict(row)
    finally:
        conn.close()


@app.delete("/api/books/{book_id}")
def remove_book(book_id: int):
    conn = get_conn()
    try:
        if not db.delete_book(conn, book_id):
            raise HTTPException(404, "书籍不存在")
        return {"deleted": book_id}
    finally:
        conn.close()


@app.get("/api/suggest")
def suggest(prefix: str = Query(..., min_length=1), limit: int = 10):
    conn = get_conn()
    try:
        rows = conn.execute("""SELECT DISTINCT title FROM entries
                               WHERE title LIKE ? LIMIT ?""",
                            (f"%{prefix}%", limit)).fetchall()
        return {"items": [r["title"] for r in rows]}
    finally:
        conn.close()
