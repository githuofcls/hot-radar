"""知乎热榜。T0 直连 JSON，免登录免 key。

坑：返回的链接是 App 内链 api.zhihu.com/questions/{id}，必须换成网页版，
否则 App 内打开体验很差（会被识别成非法请求）。
"""

from __future__ import annotations

from .._base import RawItem, Source, UA_IPHONE, get_json, parse_heat, strip_html


class Zhihu(Source):
    id = "zhihu"
    name = "知乎热榜"
    tier = "T0"
    every_minutes = 30
    category = "society"
    serious = False
    homepage = "https://www.zhihu.com/hot"

    API = "https://api.zhihu.com/topstory/hot-list?limit=30"

    def fetch(self, session):
        return get_json(session, self.API, headers={"User-Agent": UA_IPHONE})

    def parse(self, payload):
        rows = (payload or {}).get("data") or []
        items: list[RawItem] = []
        for rank, row in enumerate(rows, 1):
            target = row.get("target") or {}
            title = target.get("title") or row.get("title") or ""
            url = target.get("url") or row.get("url") or ""
            url = url.replace("api.zhihu.com/questions/", "www.zhihu.com/question/")
            if url.startswith("/"):
                url = "https://www.zhihu.com" + url
            items.append(
                RawItem(
                    source_id=self.id,
                    title=title,
                    url=url,
                    heat=parse_heat(row.get("detail_text")),
                    rank=rank,
                    summary=strip_html(target.get("excerpt")),
                )
            )
        return items