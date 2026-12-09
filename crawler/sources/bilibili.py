"""B 站热搜。T0 直连 JSON。

坑：列表里的 uri 大多是空串，官方不给可点链接，自己拼搜索页。
"""

from __future__ import annotations

from urllib.parse import quote

from .._base import RawItem, Source, get_json, parse_heat, strip_html


class Bilibili(Source):
    id = "bilibili"
    name = "B站热搜"
    tier = "T0"
    every_minutes = 30
    category = "tech"
    serious = False
    homepage = "https://www.bilibili.com/"

    API = "https://api.bilibili.com/x/web-interface/search/square?limit=20"

    def fetch(self, session):
        return get_json(session, self.API, headers={"Referer": "https://www.bilibili.com/"})

    def parse(self, payload):
        data = (payload or {}).get("data") or {}
        # 2026-12 改版：data.result -> data.trending.list
        # 保留旧路径兜底，两个形态都认，避免下一次改版直接全空
        trending = data.get("trending")
        rows = (trending or {}).get("list") if isinstance(trending, dict) else None
        if not rows:
            rows = data.get("result") or []
        items: list[RawItem] = []
        for rank, row in enumerate(rows, 1):
            title = row.get("keyword") or row.get("show_name") or ""
            if not title:
                continue
            url = row.get("uri") or f"https://search.bilibili.com/all?keyword={quote(str(title))}"
            items.append(
                RawItem(
                    source_id=self.id,
                    title=title,
                    url=url,
                    heat=parse_heat(row.get("heat_score")),
                    rank=rank,
                    summary=strip_html(row.get("description")),
                )
            )
        return items