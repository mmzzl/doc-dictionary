"""SQLite 存储层：Book（书）+ Entry（词条）。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data" / "dictionary.db"


def connect(db_path: str = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            description TEXT DEFAULT '',
            source TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            section TEXT DEFAULT '',
            content TEXT NOT NULL,
            url TEXT DEFAULT '',
            ord INTEGER DEFAULT 0,
            FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_entries_book ON entries(book_id);
        CREATE INDEX IF NOT EXISTS idx_entries_title ON entries(title);
    """)
    conn.commit()


def upsert_book(conn: sqlite3.Connection, name: str, description: str = "",
                source: str = "", replace: bool = False) -> int:
    row = conn.execute("SELECT id FROM books WHERE name=?", (name,)).fetchone()
    if row:
        bid = row["id"]
        if replace:
            conn.execute("DELETE FROM entries WHERE book_id=?", (bid,))
            conn.execute("UPDATE books SET description=?, source=?, created_at=CURRENT_TIMESTAMP WHERE id=?",
                         (description, source, bid))
        conn.commit()
        return bid
    cur = conn.execute("INSERT INTO books(name, description, source) VALUES(?,?,?)",
                       (name, description, source))
    conn.commit()
    return cur.lastrowid


def insert_entries(conn: sqlite3.Connection, book_id: int, entries: list[dict]) -> int:
    rows = [(book_id, e["title"], e.get("section", ""), e["content"],
             e.get("url", ""), e.get("order", 0)) for e in entries]
    conn.executemany(
        "INSERT INTO entries(book_id,title,section,content,url,ord) VALUES(?,?,?,?,?,?)", rows)
    conn.commit()
    return len(rows)


def list_books(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("""
        SELECT b.*, COUNT(e.id) AS entry_count
        FROM books b LEFT JOIN entries e ON e.book_id=b.id
        GROUP BY b.id ORDER BY b.id
    """).fetchall()
    return [dict(r) for r in rows]


def delete_book(conn: sqlite3.Connection, book_id: int) -> bool:
    conn.execute("DELETE FROM entries WHERE book_id=?", (book_id,))
    cur = conn.execute("DELETE FROM books WHERE id=?", (book_id,))
    conn.commit()
    return cur.rowcount > 0
