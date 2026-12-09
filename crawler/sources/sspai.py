"""少数派。T1 官方 RSS。"""

from __future__ import annotations

from .rss import RssSource


class Sspai(RssSource):
    id = "sspai"
    name = "少数派"
    tier = "T1"
    every_minutes = 60
    category = "tech"
    serious = True
    homepage = "https://sspai.com/"
    FEED = "https://sspai.com/feed"