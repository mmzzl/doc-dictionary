"""中文关键词检索：字符 bigram 覆盖度 + 字段加权 + 片段高亮。

不依赖 jieba 等分词库，纯 Python 实现，短查询和中文技术词都能命中。
"""

from __future__ import annotations

import html
import re
from collections import Counter


def tokenize(text: str) -> Counter:
    """中文按字 + 相邻双字切分；英文/数字按词切分。"""
    text = text.lower()
    tokens = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", text)
    grams = Counter(tokens)
    for i in range(len(tokens) - 1):
        if len(tokens[i]) == 1 and len(tokens[i + 1]) == 1:
            grams[tokens[i] + tokens[i + 1]] += 1
    return grams


def score_row(query_grams: Counter, title: str, section: str, content: str) -> float:
    t = tokenize(title)
    s = tokenize(section)
    c = tokenize(content)
    score = 0.0
    for g, qw in query_grams.items():
        if len(g) >= 2:  # 双字/词权重更高
            w = 3.0
        else:
            w = 1.0
        if g in t:
            score += qw * w * 4.0
        if g in s:
            score += qw * w * 2.0
        if g in c:
            score += qw * w * min(c[g], 5) ** 0.5
    return score


def make_snippet(content: str, keywords: list[str], width: int = 160) -> str:
    """截取包含关键词的片段并高亮（用 <mark> 包裹，前端按富文本渲染）。"""
    lowered = content.lower()
    pos = -1
    matched_kw = ""
    for kw in keywords:
        p = lowered.find(kw.lower())
        if p >= 0:
            pos = p
            matched_kw = kw
            break
    if pos < 0:
        snippet = content[:width]
    else:
        start = max(0, pos - width // 3)
        end = min(len(content), start + width)
        snippet = content[start:end]
        if start > 0:
            snippet = "…" + snippet
        if end < len(content):
            snippet = snippet + "…"

    safe = html.escape(snippet)
    for kw in sorted(set(keywords + ([matched_kw] if matched_kw else [])), key=len, reverse=True):
        if not kw:
            continue
        pattern = re.compile(re.escape(html.escape(kw)), re.IGNORECASE)
        safe = pattern.sub(lambda m: f"<mark>{m.group(0)}</mark>", safe)
    return safe


def search_entries(rows: list[dict], query: str, limit: int = 20) -> list[dict]:
    """对给定词条列表按 query 打分排序，返回带高亮片段的结果。"""
    query = query.strip()
    if not query:
        return []
    keywords = [k for k in re.split(r"\s+", query) if k]
    qgrams = tokenize(query)
    scored = []
    for r in rows:
        sc = score_row(qgrams, r["title"], r.get("section", ""), r["content"])
        if sc > 0:
            scored.append((sc, r))
    scored.sort(key=lambda x: -x[0])

    out = []
    for sc, r in scored[:limit]:
        out.append({
            "id": r["id"],
            "book_id": r["book_id"],
            "book_name": r.get("book_name", ""),
            "title": r["title"],
            "section": r.get("section", ""),
            "url": r.get("url", ""),
            "snippet": make_snippet(r["content"], keywords),
            "score": round(sc, 2),
        })
    return out
