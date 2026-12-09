"""RSS 解析工具 + 通用 RSS 源。

用一个宽松的解析器而不是写死 channel/item 路径：
- 兼容 RSS 2.0（item）和 Atom（entry）
- 兼容带命名空间的 feed
- link 在 Atom 里是属性而不是文本，单独处理

这样换一家 RSS 源不用改代码，只改 URL。
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from .._base import ParseErr, RawItem, Source, request, strip_html


def _localname(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _parse_date(value: str) -> str | None:
    if not value:
        return None
    from email.utils import parsedate_to_datetime

    for parser in (parsedate_to_datetime, datetime.fromisoformat):
        try:
            dt = parser(value)
        except (TypeError, ValueError):
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds")
    return None


def parse_feed(text: str) -> list[dict]:
    if not text or not text.strip():
        raise ParseErr("RSS 内容为空")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ParseErr(f"RSS 解析失败: {exc}") from exc

    records: list[dict] = []
    for node in root.iter():
        if _localname(node.tag) not in ("item", "entry"):
            continue
        rec: dict[str, str] = {}
        for child in list(node):
            name = _localname(child.tag)
            if name == "link" and not (child.text or "").strip():
                rec["link"] = child.get("href") or rec.get("link", "")
                continue
            value = (child.text or "").strip()
            if not value:
                continue
            rec.setdefault(name, value)
        if rec.get("title"):
            records.append(rec)
    if not records:
        raise ParseErr("RSS 中找不到 item/entry")
    return records


class RssSource(Source):
    """只实现 feed 地址的 RSS 源。子类覆盖 FEED / 分类即可。"""

    FEED = ""

    def fetch(self, session):
        resp = request(session, "GET", self.FEED, accept_json=False)
        return resp.text

    def parse(self, payload):
        items: list[RawItem] = []
        for rank, rec in enumerate(parse_feed(payload), 1):
            items.append(
                RawItem(
                    source_id=self.id,
                    title=rec.get("title", ""),
                    url=rec.get("link") or rec.get("guid", ""),
                    heat=None,
                    rank=rank,
                    published_at=_parse_date(rec.get("pubdate") or rec.get("published") or rec.get("updated") or ""),
                    summary=strip_html(rec.get("description") or rec.get("summary") or "")[:200],
                )
            )
        return items