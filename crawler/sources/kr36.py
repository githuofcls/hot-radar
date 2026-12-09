"""36 氪热榜。T0，但它是唯一的 POST。

坑：
- 参数是官网页面自己发的固定 body，照抄即可，没有签名。
- 标题藏在 templateMaterial.widgetTitle，ID 是 itemId，正文页要自己拼。
- publishTime 是毫秒级时间戳（华尔街见闻是秒级，两家容易搞混）。
"""

from __future__ import annotations

from datetime import datetime, timezone

from .._base import RawItem, Source, post_json, strip_html

_API = "https://gateway.36kr.com/api/mis/nav/home/nav/rank/hot"
_BODY = {"partner_id": "web", "param": {"siteId": 1, "platformId": 2}}


def _find_key(node, key: str):
    """递归找第一个同名 key，避免写死层级。"""
    if isinstance(node, dict):
        if key in node:
            return node[key]
        for value in node.values():
            found = _find_key(value, key)
            if found is not None:
                return found
    elif isinstance(node, list):
        for value in node:
            found = _find_key(value, key)
            if found is not None:
                return found
    return None


def _ms_to_iso(value) -> str | None:
    try:
        ts = float(value)
    except (TypeError, ValueError):
        return None
    if ts > 1e12:  # 毫秒
        ts = ts / 1000.0
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(timespec="seconds")


class Kr36(Source):
    id = "36kr"
    name = "36氪热榜"
    tier = "T0"
    every_minutes = 30
    category = "finance"
    serious = True
    homepage = "https://36kr.com/hot-list/catalog"

    def fetch(self, session):
        return post_json(session, _API, json_body=_BODY, accept_json=True)

    def parse(self, payload):
        rows = _find_key(payload, "hotRankList") or []
        items: list[RawItem] = []
        for rank, row in enumerate(rows, 1):
            material = row.get("templateMaterial") or {}
            title = material.get("widgetTitle") or row.get("widgetTitle") or ""
            item_id = row.get("itemId") or material.get("itemId") or ""
            url = f"https://36kr.com/p/{item_id}" if item_id else "https://36kr.com/hot-list/catalog"
            items.append(
                RawItem(
                    source_id=self.id,
                    title=title,
                    url=url,
                    heat=None,
                    rank=rank,
                    published_at=_ms_to_iso(material.get("publishTime") or row.get("publishTime")),
                    summary=strip_html(material.get("summary") or row.get("summary")),
                )
            )
        return items