"""微博「要闻/社会」子榜。T2、2 小时一次、允许失败。

这里有一个刻意的"宁可不取"设计，值得单独说明：

微博主榜（热搜榜）娱乐占比极高，直接取会把你最想过滤的东西全带进来。
而子榜接口的形态不稳定，有的需要 Cookie、有的要 band_id 参数，海外 IP
还可能被限。所以本适配器：

- 没配置 WEIBO_BAND_ID / WEIBO_COOKIE 时 → 抛 PolicyErr 主动跳过，
  status.json 里显示 stage=policy、kind=PolicySkip，一眼能看出是"故意没取"，
  而不是"坏了"。
- 绝不静默回退到主榜。那是最典型的数据污染：表面上有数据，实际上全是噪音。
"""

from __future__ import annotations

import os
from urllib.parse import quote

from .._base import PolicyErr, RawItem, Source, get_json, parse_heat


class Weibo(Source):
    id = "weibo"
    name = "微博要闻榜"
    tier = "T2"
    every_minutes = 120
    category = "society"
    serious = False
    homepage = "https://weibo.com/hot/weibo"

    API = "https://weibo.com/ajax/statuses/hot_band"

    def fetch(self, session):
        band_id = (os.getenv("WEIBO_BAND_ID") or "").strip()
        cookie = (os.getenv("WEIBO_COOKIE") or "").strip()
        if not band_id and not cookie:
            raise PolicyErr("未配置 WEIBO_BAND_ID / WEIBO_COOKIE，跳过以免主榜娱乐内容污染")

        url = self.API + (f"?band_id={band_id}" if band_id else "")
        headers = {"Referer": "https://weibo.com/hot"}
        if cookie:
            headers["Cookie"] = cookie
        self.last_note = "band" if band_id else "cookie"
        return get_json(session, url, headers=headers)

    def parse(self, payload):
        rows = (((payload or {}).get("data") or {}).get("band_list")) or []
        items: list[RawItem] = []
        for rank, row in enumerate(rows, 1):
            title = row.get("word") or row.get("note") or row.get("word_scheme") or ""
            if not title:
                continue
            word = str(title).strip("#")
            items.append(
                RawItem(
                    source_id=self.id,
                    title=title,
                    url=f"https://s.weibo.com/weibo?q={quote('#' + word + '#')}",
                    heat=parse_heat(row.get("num") or row.get("raw_hot")),
                    rank=rank,
                )
            )
        return items