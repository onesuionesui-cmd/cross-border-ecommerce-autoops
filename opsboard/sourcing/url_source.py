# -*- coding: utf-8 -*-
"""1688 搜索/类目链接解析。

只做“链接 -> 采集参数”的确定性转换，不访问网络：
- 关键词：1688 搜索页用 GBK percent-encoding，UTF-8 会变成乱码，这里按字节还原
- 排序：sortType / descendOrder
- 分页：beginPage
"""

from __future__ import annotations

import urllib.parse
from dataclasses import dataclass, field

SEARCH_HOSTS = ("s.1688.com", "search.1688.com", "pre-search.1688.com")

SORT_LABELS = {
    "va_sales360": "销量",
    "va_quantity": "成交额",
    "price": "价格",
    "va_online_time": "上新时间",
}

RESTRICTED_HOSTS_MSG = "只支持 s.1688.com / search.1688.com 的搜索或类目链接"


@dataclass
class SearchEntry:
    url: str
    host: str = ""
    keywords: str = ""
    keywords_raw: str = ""
    sort_type: str = ""
    descend: bool = False
    begin_page: int = 1
    page_size: int = 60
    spm: str = ""
    charset: str = "gbk"
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems

    @property
    def sort_label(self) -> str:
        if not self.sort_type:
            return "综合"
        label = SORT_LABELS.get(self.sort_type, self.sort_type)
        return f"{label}{'降序' if self.descend else '升序'}"


def decode_keywords(raw: str) -> str:
    """还原 1688 的 GBK 关键词；已是明文或 UTF-8 时原样返回。"""
    raw = (raw or "").strip()
    if not raw:
        return ""
    if "%" not in raw:
        return raw
    data = urllib.parse.unquote_to_bytes(raw)
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    for enc in ("gb18030", "gbk"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw


def _raw_query(url: str) -> dict[str, str]:
    """不做 URL 解码地取查询串，避免关键词被 UTF-8 误解码。"""
    query = urllib.parse.urlsplit(url).query
    out: dict[str, str] = {}
    for part in query.split("&"):
        if not part:
            continue
        key, _, value = part.partition("=")
        out.setdefault(urllib.parse.unquote(key), value)
    return out


def _int(value: str, default: int) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def parse_search_url(url: str) -> SearchEntry:
    url = (url or "").strip()
    entry = SearchEntry(url=url)
    if not url:
        entry.problems.append("链接为空")
        return entry
    parts = urllib.parse.urlsplit(url)
    entry.host = (parts.hostname or "").lower()
    if entry.host not in SEARCH_HOSTS:
        entry.problems.append(RESTRICTED_HOSTS_MSG)
        return entry
    if not parts.path.startswith("/selloffer/offer_search.htm"):
        entry.problems.append("不是 1688 商品搜索页链接")

    query = _raw_query(url)
    entry.keywords_raw = query.get("keywords", "")
    entry.keywords = decode_keywords(entry.keywords_raw)
    entry.sort_type = query.get("sortType", "")
    entry.descend = query.get("descendOrder", "").lower() == "true"
    entry.begin_page = max(1, _int(query.get("beginPage", "1"), 1))
    entry.page_size = max(1, min(_int(query.get("pageSize", "60"), 60), 60))
    entry.spm = query.get("spm", "")
    if not entry.keywords:
        entry.problems.append("链接里没有 keywords 参数")
    return entry


def page_url(url: str, page: int) -> str:
    """在不丢其他参数的前提下改写 beginPage。"""
    parts = urllib.parse.urlsplit(url)
    pairs: list[tuple[str, str]] = []
    found = False
    for part in parts.query.split("&"):
        if not part:
            continue
        key, _, value = part.partition("=")
        if urllib.parse.unquote(key) == "beginPage":
            value = str(max(1, int(page)))
            found = True
        pairs.append((key, value))
    if not found:
        pairs.append(("beginPage", str(max(1, int(page)))))
    query = "&".join(f"{k}={v}" if v != "" else k for k, v in pairs)
    return urllib.parse.urlunsplit((parts.scheme or "https", parts.netloc, parts.path, query, parts.fragment))


def describe(entry: SearchEntry) -> str:
    if not entry.ok:
        return "；".join(entry.problems)
    return f"{entry.keywords} · {entry.sort_label} · 从第 {entry.begin_page} 页开始"
