"""源注册表。

所有源在这里登记一次。新增源只需要：
1. 在 sources/ 下写一个适配器（只实现 fetch/parse）
2. 在这里 import 并加入 all_sources()
3. 需要时在 config/sources.json 里覆盖 enabled / every_minutes

T0 直连 JSON → T1 官方 RSS → T2 RSSHub。
降级链是结构性的，不靠"某个源坏了再临时想办法"。
"""

from __future__ import annotations

from .baidu import Baidu
from .bilibili import Bilibili
from .github_trending import GithubTrending
from .ithome import Ithome
from .kr36 import Kr36
from .rsshub import RssHubSource
from .sspai import Sspai
from .wallstcn import Wallstcn
from .weibo import Weibo
from .zhihu import Zhihu


def all_sources() -> list:
    return [
        # T0：公开 JSON 接口，优先
        Zhihu(),
        Baidu(),
        Bilibili(),
        Kr36(),
        Wallstcn(),
        # T1：官方 RSS
        Ithome(),
        Sspai(),
        GithubTrending(),
        # T2：子榜/需参数，允许失败
        Weibo(),
        # T2：RSSHub，路由已用 --probe 实测可用后再开
        RssHubSource("thepaper", "澎湃新闻", "/thepaper/featured", category="society"),
        RssHubSource("caixin", "财新", "/caixin/latest", category="finance"),
        RssHubSource("cctv", "央视新闻", "/cctv/world", category="world"),
        RssHubSource("cctvcn", "央视国内", "/cctv/china", category="politics"),
        RssHubSource("govzc", "最新政策", "/gov/zhengce/zuixin", category="politics"),
        RssHubSource("zaobao", "联合早报", "/zaobao/realtime/china", category="world"),
    ]