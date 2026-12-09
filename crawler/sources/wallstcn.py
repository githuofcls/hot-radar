"""华尔街见闻快讯。T0 直连 JSON，财经场景质量最好的一家。

坑（三个字段要洗）：
- content 是 HTML 片段，直接用会带标签 → strip_html
- 短快讯没有 title，要用正文前 120 字兜底
- display_time 是秒级时间戳（36氪是毫秒，别搞混）
"""

from __future__ import annotations

from datetime import datetime, timezone

from .._base import RawItem, Source, SourceError, UpstreamErr, get_json, strip_html

# 2026-12 实测：旧域名 api-one.wallstcn.com 已无 DNS 记录（官方迁移），
# 新域名 api-one-wscn.awtmt.com 可用且字段一致。保留旧域名作为兜底。
HOSTS = ["https://api-one-wscn.awtmt.com", "https://api-one.wallstcn.com"]
PATH = "/apiv1/content/lives?channel=global-channel&limit=30"


def _sec_to_iso(value) -> str | None:
    try:
        ts = float(value)
    except (TypeError, ValueError):
        return None
    if ts > 1e12:  # 防御：万一上游改成毫秒
        ts = ts / 1000.0
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(timespec="seconds")


class Wallstcn(Source):
    id = "wallstcn"
    name = "华尔街见闻"
    tier = "T0"
    every_minutes = 30
    category = "finance"
    serious = True
    homepage = "https://wallstreetcn.com/livenews"

    API = "https://api-one-wscn.awtmt.com/apiv1/content/lives?channel=global-channel&limit=30"

    def fetch(self, session):
        last: SourceError | None = None
        for host in HOSTS:
            try:
                payload = get_json(session, host + PATH)
            except SourceError as exc:
                last = exc
                continue
            self.last_note = host
            return payload
        raise last or UpstreamErr("华尔街见闻所有域名均不可用")

    def parse(self, payload):
        rows = (((payload or {}).get("data") or {}).get("items")) or []
        items: list[RawItem] = []
        for rank, row in enumerate(rows, 1):
            body = strip_html(row.get("content_text") or row.get("content"))
            title = strip_html(row.get("title"))
            if not title:
                title = body[:120]
            if not title:
                continue
            url = row.get("uri") or f"https://wallstreetcn.com/livenews/{row.get('id', '')}"
            items.append(
                RawItem(
                    source_id=self.id,
                    title=title,
                    url=url,
                    heat=None,
                    rank=rank,
                    published_at=_sec_to_iso(row.get("display_time")),
                    summary=body[:200],
                )
            )
        return items