"""百度热搜。T0 直连 JSON，免登录免 key。

坑一：JSON 嵌套三层（cards[].content[].content[]），用固定路径解析极易
      因改版整体崩掉。这里改成「递归找带 word 字段的对象」，结构变一层
      也不会立刻失效——少一次"改版→修解析→再改版"的循环。
坑二：url 是 m.baidu.com 搜索页而非新闻原页，这是热搜词条的天性，接受。
坑三：iPhone UA 最稳。
"""

from __future__ import annotations

from urllib.parse import quote

from .._base import RawItem, Source, UA_IPHONE, get_json, parse_heat, strip_html


def _collect(node, out: list[dict]) -> None:
    if isinstance(node, dict):
        if isinstance(node.get("word"), str) and node["word"].strip():
            out.append(node)
            return
        for value in node.values():
            _collect(value, out)
    elif isinstance(node, list):
        for value in node:
            _collect(value, out)


class Baidu(Source):
    id = "baidu"
    name = "百度热搜"
    tier = "T0"
    every_minutes = 30
    category = "society"
    serious = False
    homepage = "https://top.baidu.com/board?tab=realtime"

    API = "https://top.baidu.com/api/board?platform=wise&tab=realtime"

    def fetch(self, session):
        return get_json(
            session,
            self.API,
            headers={"User-Agent": UA_IPHONE, "Referer": "https://top.baidu.com/board"},
        )

    def parse(self, payload):
        rows: list[dict] = []
        _collect((payload or {}).get("data"), rows)

        items: list[RawItem] = []
        seen: set[str] = set()
        for row in rows:
            word = (row.get("word") or "").strip()
            if not word or word in seen:
                continue
            seen.add(word)
            items.append(
                RawItem(
                    source_id=self.id,
                    title=word,
                    url=row.get("url") or row.get("appUrl") or f"https://www.baidu.com/s?wd={quote(word)}",
                    heat=parse_heat(row.get("hotScore") or row.get("hot")),
                    rank=len(items) + 1,
                    summary=strip_html(row.get("desc")),
                )
            )
        return items