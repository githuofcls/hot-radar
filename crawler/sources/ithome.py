"""IT 之家。T1 官方 RSS，比抓接口稳，成本也更低。"""

from __future__ import annotations

from .rss import RssSource


class Ithome(RssSource):
    id = "ithome"
    name = "IT之家"
    tier = "T1"
    every_minutes = 60
    category = "tech"
    serious = True
    homepage = "https://www.ithome.com/"
    FEED = "https://www.ithome.com/rss/"