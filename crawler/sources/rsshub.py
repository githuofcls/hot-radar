"""RSSHub 通用源。T2，默认关闭。

公共实例限流、国内访问不稳，所以：
- 多实例逐个尝试，记录最终生效的实例（last_note），便于排查"到底是哪个实例坏了"
- 默认 enabled=False，等你在本地用 --probe 验证路由存在后再打开
  （路由是否可用属于外部事实，不能写死在代码里假装可用）
"""

from __future__ import annotations

import os

from .._base import SourceError, request
from .rss import RssSource

# 2026-12 实测：rsshub.app 连接超时、pseudoyu 连接失败；
# hub.slarker.me 四条路由全通，rssforever 部分可用（澎湃/联合早报 503）。
# 顺序即优先级，失败自动切下一个。
DEFAULT_INSTANCES = ["https://hub.slarker.me", "https://rsshub.rssforever.com"]


def instances() -> list[str]:
    raw = (os.getenv("RSSHUB_INSTANCES") or "").strip()
    if not raw:
        return list(DEFAULT_INSTANCES)
    return [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]


class RssHubSource(RssSource):
    def __init__(
        self,
        sid: str,
        name: str,
        route: str,
        *,
        category: str = "society",
        every_minutes: int = 60,
        serious: bool = True,
        enabled: bool = False,
    ):
        self.id = sid
        self.name = name
        self.route = route
        self.category = category
        self.every_minutes = every_minutes
        self.serious = serious
        self.enabled = enabled
        self.tier = "T2"
        self.homepage = "https://docs.rsshub.app/"

    def fetch(self, session):
        last: SourceError | None = None
        for base in instances():
            try:
                text = request(session, "GET", base + self.route, accept_json=False).text
            except SourceError as exc:
                last = exc
                continue
            self.last_note = base
            return text
        raise last or SourceError("所有 RSSHub 实例均不可用")