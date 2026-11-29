"""导入 gin 中文文档作为第一本书。用法：python import_gin.py"""

from __future__ import annotations

import database as db
from crawler import crawl_site

START = "https://gin-gonic.com/zh-cn/docs/"
NAME = "Gin 中文文档"


def main():
    print("开始抓取", START)
    entries, errors = crawl_site(START, max_pages=200, delay=0.2)
    print(f"抓取页面完成，切出词条 {len(entries)} 条，错误 {len(errors)} 条")
    for e in errors[:5]:
        print("  !", e)
    if not entries:
        print("未获取到内容，终止")
        return

    conn = db.connect()
    db.init_db(conn)
    bid = db.upsert_book(conn, NAME, "Gin Web Framework 官方文档中文版",
                         START, replace=True)
    n = db.insert_entries(conn, bid, entries)
    conn.close()
    print(f"已写入《{NAME}》 book_id={bid}，共 {n} 条词条")

    # 样例查询
    from search import search_entries
    rows = [dict(r) for r in conn.execute(
        "SELECT e.*, b.name AS book_name FROM entries e JOIN books b ON b.id=e.book_id"
    ).fetchall()] if False else []
    conn2 = db.connect()
    rows = [dict(r) for r in conn2.execute(
        "SELECT e.*, b.name AS book_name FROM entries e JOIN books b ON b.id=e.book_id"
    ).fetchall()]
    for q in ("中间件", "路由分组", "binding", "文件上传"):
        res = search_entries(rows, q, 3)
        print(f"\n查询[{q}] -> {len(res)} 条")
        for r in res:
            print("  -", r["title"], "|", r["snippet"][:100])
    conn2.close()


if __name__ == "__main__":
    main()
