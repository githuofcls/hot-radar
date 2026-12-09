"""GitHub Trending。T1，默认关闭。

HTML 解析是所有形态里最脆的一种（改版即失效），所以：
- 默认 enabled=False，需要时在 config/sources.json 里打开
- 解析失败会变成 EmptyResult/ParseError，在 status.json 里可见，
  不会静默吞掉
"""

from __future__ import annotations

import re

from .._base import RawItem, Source, request

_ROW_RE = re.compile(
    r'<h2[^>]*class="[^"]*lh-condensed[^"]*"[^>]*>\s*<a[^>]*href="/([^"/]+/[^"/]+)"[^>]*>(.*?)</a>',
    re.S,
)


class GithubTrending(Source):
    id = "github"
    name = "GitHub Trending"
    tier = "T1"
    every_minutes = 60
    category = "tech"
    serious = True
    homepage = "https://github.com/trending"
    enabled = False

    FEED = "https://github.com/trending?since=daily"

    def fetch(self, session):
        return request(session, "GET", self.FEED, accept_json=False).text

    def parse(self, payload):
        items: list[RawItem] = []
        for rank, (path, name) in enumerate(_ROW_RE.findall(payload or ""), 1):
            repo = re.sub(r"<[^>]+>", "", name).strip()
            repo = re.sub(r"\s+", " ", repo)
            items.append(
                RawItem(
                    source_id=self.id,
                    title=repo or path,
                    url=f"https://github.com/{path}",
                    rank=rank,
                    summary=path,
                )
            )
        return items