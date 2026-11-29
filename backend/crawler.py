"""通用文档抓取与词条切分。

支持两类输入：
1. 文档站 URL：给定入口页，BFS 抓取同域页面，按 main/h1/h2 切词条（适配 Starlight/Docusaurus 等）；
2. 本地 .md / .txt 文件：按标题层级切词条。

切分后的 Entry 结构：
    {"title":..., "content":..., "section":..., "url":..., "order":...}
"""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

HEADING_TAGS = ("h1", "h2", "h3", "h4")

# 文档站常见的导航/占位标题，无实质内容，会污染语义检索结果
NOISE_TITLES = {"另请参阅", "参见", "相关", "子页面", "下一步", "学习资源",
                "参考", "see also", "navigation", "目录", "本页内容",
                "本节内容", "试一试", "示例", "注意", "提示"}


def clean_text(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def html_to_entries(html: str, url: str = "") -> list[dict]:
    """把一个 HTML 页面切成词条。

    优先取 <main data-pagefind-body> 或 <article>，找不到则退回 <body>。
    以 h1 为页标题，h2/h3 为分节标题，每个分节生成一个词条。
    """
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "aside", "footer", "header"]):
        tag.decompose()

    main = soup.find("main", attrs={"data-pagefind-body": True}) or \
           soup.find("main") or soup.find("article") or soup.body
    if main is None:
        return []

    h1 = main.find("h1")
    page_title = clean_text(h1.get_text(" ", strip=True)) if h1 else "未命名页面"
    if h1:
        h1.decompose()

    # 右侧"本页内容"目录通常也是 h2，移除导航容器
    for div in main.find_all(["div", "nav"], class_=lambda c: c and any(
            k in str(c) for k in ("right-sidebar", "on-this-page", "toc"))):
        div.decompose()

    entries: list[dict] = []
    blocks: list[tuple[str, str, list[str]]] = []  # (标题, 级别, 内容行)
    current_title = page_title
    current_lines: list[str] = []

    def flush():
        body = clean_text("\n".join(current_lines))
        if body:
            entries.append({
                "title": current_title,
                "section": page_title,
                "content": body,
                "url": url,
                "order": len(entries),
            })

    for el in main.descendants:
        if getattr(el, "name", None) in HEADING_TAGS:
            flush()
            current_title = clean_text(el.get_text(" ", strip=True))
            current_lines = []
        elif isinstance(el, str):
            s = el.strip()
            if s:
                current_lines.append(s)
    flush()

    # 若整页无 h2 分节，至少保留一条完整内容
    if not entries:
        entries = [{
            "title": page_title,
            "section": page_title,
            "content": clean_text(main.get_text("\n", strip=True)),
            "url": url,
            "order": 0,
        }]
    return [e for e in entries
            if len(e["content"]) >= 8 and e["title"].strip() not in NOISE_TITLES]


def extract_links(html: str, base_url: str, prefix: str) -> list[str]:
    """从页面中提取符合 prefix 的同域链接。"""
    soup = BeautifulSoup(html, "lxml")
    out = set()
    host = urlparse(base_url).netloc
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.startswith("#") or href.startswith("javascript:"):
            continue
        full = urljoin(base_url, href)
        p = urlparse(full)
        if p.netloc == host and p.path.startswith(prefix) and not p.query:
            out.add(full.split("#")[0])
    return sorted(out)


def crawl_site(start_url: str, max_pages: int = 200, delay: float = 0.3,
               prefix: str = None) -> tuple[list[dict], list[str]]:
    """BFS 抓取文档站。prefix 默认取入口页路径（如 /zh-cn/docs/）。"""
    import httpx

    prefix = prefix or urlparse(start_url).path
    if not prefix.endswith("/"):
        prefix += "/"
    visited: set[str] = set()
    queue: list[str] = [start_url.rstrip("/") + "/"]
    entries: list[dict] = []
    errors: list[str] = []

    with httpx.Client(timeout=20, follow_redirects=True,
                      headers={"User-Agent": "Mozilla/5.0 DocDictionary/1.0"}) as client:
        while queue and len(visited) < max_pages:
            url = queue.pop(0)
            if url in visited:
                continue
            visited.add(url)
            try:
                resp = client.get(url)
                if resp.status_code != 200:
                    errors.append(f"{resp.status_code} {url}")
                    continue
                entries.extend(html_to_entries(resp.text, url))
                for link in extract_links(resp.text, url, prefix):
                    if link not in visited and link not in queue:
                        queue.append(link)
            except Exception as exc:
                errors.append(f"{type(exc).__name__}: {url} {exc}")
            if delay:
                import time
                time.sleep(delay)
    return entries, errors


def file_to_entries(path: str, source_name: str = None) -> list[dict]:
    """本地 md/txt 按标题切词条。"""
    from pathlib import Path

    p = Path(path)
    text = p.read_text(encoding="utf-8", errors="replace")
    title_re = re.compile(r"^(#{1,4})\s+(.+)$")
    entries = []
    current_title = source_name or p.stem
    lines: list[str] = []

    def flush():
        body = clean_text("\n".join(lines))
        if body:
            entries.append({
                "title": current_title,
                "section": source_name or p.stem,
                "content": body,
                "url": str(p),
                "order": len(entries),
            })

    for line in text.splitlines():
        m = title_re.match(line)
        if m:
            flush()
            current_title = m.group(2).strip()
            lines = []
        else:
            lines.append(line)
    flush()
    return entries
