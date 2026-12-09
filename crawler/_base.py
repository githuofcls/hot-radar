"""统一契约层。

设计原则（对应 docs/CONTRACT.md 的「诊断纪律」）：

1. fetch() 与 parse() 必须分开
   - fetch 只负责网络，parse 只负责解析。
   - 拆开之后可以用 fixtures 做离线回归：源站改版时只改 parse，
     不联网就能验证有没有改坏，避免"改完上线才发现修坏了"。
2. 异常必须分类抛出
   - status.json 的 stage/kind 才能告诉你是「超时 / 被拦 / 改版 / 空结果」，
     而不是笼统的「这个源坏了」。根因定位靠这一层。
3. 一个源失败不阻塞其他源
   - 所有异常都在 run_source() 里被接住，转成 SourceResult。
"""

from __future__ import annotations

import html
import random
import re
import time
from dataclasses import dataclass, field
from typing import Any

import requests

UA_DESKTOP = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
UA_IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1"
)

DEFAULT_TIMEOUT = 15
DEFAULT_RETRIES = 1

# 哨兵：区分「没传 payload（走网络）」和「传了 None（fixtures 里的空值）」
_MISSING = object()


# ---------------------------------------------------------------- 异常分类


class SourceError(Exception):
    """所有源异常的基类。stage/kind 会直接落到 status.json。"""

    stage = "fetch"
    kind = "Unknown"

    def __init__(self, message: str = "", http_status: int | None = None):
        super().__init__(message or self.kind)
        self.http_status = http_status


class TimeoutErr(SourceError):
    """网络超时：通常是源站慢，换时间重试即可。"""

    kind = "Timeout"


class BlockedErr(SourceError):
    """401/403/429：被拦、需要 Cookie、或频率超限。不重试，直接冷却。"""

    kind = "Blocked"


class UpstreamErr(SourceError):
    """5xx / 4xx（非拦截类）/ 连接错误：上游故障。"""

    kind = "Upstream"


class ParseErr(SourceError):
    """响应拿到了但结构不对：源站改版的典型信号。"""

    stage = "parse"
    kind = "ParseError"


class EmptyResultErr(SourceError):
    """HTTP 200 但解析出 0 条：可能是改版，也可能是风控返回空。"""

    stage = "parse"
    kind = "EmptyResult"


class PolicyErr(SourceError):
    """主动跳过（例如微博未配置子榜参数，宁可不取也不污染主榜）。"""

    stage = "policy"
    kind = "PolicySkip"


# ---------------------------------------------------------------- 数据结构


@dataclass
class RawItem:
    """适配器输出的统一条目。任何源都必须能映射到这九个字段。"""

    source_id: str
    title: str
    url: str = ""
    heat: float | None = None
    rank: int | None = None
    published_at: str | None = None  # ISO8601，UTC
    summary: str = ""
    extra: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.source_id is None:
            self.source_id = ""


@dataclass
class SourceResult:
    """一次源执行的完整结果。除了 items，全部字段都进 status.json。"""

    id: str
    name: str = ""
    tier: str = "T0"
    ok: bool = False
    stage: str = "init"
    kind: str | None = None
    error: str | None = None
    http_status: int | None = None
    ms: int = 0
    note: str | None = None
    items: list[RawItem] = field(default_factory=list)
    raw_payload: Any = None  # 仅用于 --save-fixtures，不落 status.json


# ---------------------------------------------------------------- HTTP


def request(
    session: requests.Session,
    method: str,
    url: str,
    *,
    headers: dict | None = None,
    json_body: Any = None,
    timeout: int = DEFAULT_TIMEOUT,
    retries: int = DEFAULT_RETRIES,
    accept_json: bool = True,
) -> requests.Response:
    """带 UA / 超时 / 有限重试的请求。

    只对「超时」和「5xx」重试；403/429 立刻抛 BlockedErr，
    避免"越修越抓、越抓越封"这种典型恶性循环。
    """
    hdrs = {"User-Agent": UA_DESKTOP, "Accept-Language": "zh-CN,zh;q=0.9"}
    if accept_json:
        hdrs["Accept"] = "application/json, text/plain, */*"
    if headers:
        hdrs.update(headers)

    last: SourceError | None = None
    for attempt in range(retries + 1):
        try:
            resp = session.request(method, url, headers=hdrs, json=json_body, timeout=timeout)
        except requests.Timeout:
            last = TimeoutErr(f"timeout {timeout}s")
        except requests.RequestException as exc:
            last = UpstreamErr(f"{type(exc).__name__}: {exc}")
        else:
            code = resp.status_code
            if code in (401, 403, 429):
                raise BlockedErr(f"HTTP {code}", http_status=code)
            if code >= 500:
                last = UpstreamErr(f"HTTP {code}", http_status=code)
            elif code >= 400:
                raise UpstreamErr(f"HTTP {code}", http_status=code)
            else:
                return resp
        if attempt < retries:
            time.sleep(1 + random.random() * 2)

    raise last or UpstreamErr("unknown network error")


def get_json(session: requests.Session, url: str, **kw: Any) -> Any:
    resp = request(session, "GET", url, **kw)
    return _decode_json(resp)


def post_json(session: requests.Session, url: str, **kw: Any) -> Any:
    resp = request(session, "POST", url, **kw)
    return _decode_json(resp)


def _decode_json(resp: requests.Response) -> Any:
    try:
        return resp.json()
    except ValueError as exc:  # 源站把 JSON 接口改成 HTML 错误页，是最常见的改版形态
        raise ParseErr(f"响应不是合法 JSON: {exc}") from exc


# ---------------------------------------------------------------- 文本工具

_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")
_BR_RE = re.compile(r"<br\s*/?>", re.I)
_NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")


def strip_html(text: str | None) -> str:
    if not text:
        return ""
    out = _BR_RE.sub(" ", text)
    out = _TAG_RE.sub("", out)
    out = html.unescape(out)
    return _SPACE_RE.sub(" ", out).strip()


def clean_title(text: str | None) -> str:
    if not text:
        return ""
    out = strip_html(text).replace("\u200b", "").replace("\ufeff", "")
    out = re.sub(r"^#+|#+$", "", out.strip())
    return out.strip(" -—·|｜")


def parse_heat(value: Any) -> float | None:
    """把 '1.2亿' / '345.6万' / '12345' / 数字统一成 float。"""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    s = str(value).replace(",", "")
    m = _NUM_RE.search(s)
    if not m:
        return None
    num = float(m.group(1))
    if "亿" in s:
        num *= 1e8
    elif "万" in s:
        num *= 1e4
    return num


def absolutize(url: str | None, base: str = "") -> str:
    if not url:
        return ""
    url = url.strip()
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return base.rstrip("/") + url
    return url


# ---------------------------------------------------------------- 源基类


class Source:
    """所有适配器的基类：只要求实现 fetch() 和 parse()。"""

    id: str = ""
    name: str = ""
    tier: str = "T0"
    every_minutes: int = 30
    category: str = "general"
    serious: bool = True  # 是否计入「严肃来源覆盖数」，这是压住娱乐事件的一维
    homepage: str = ""
    enabled: bool = True

    def fetch(self, session: requests.Session) -> Any:  # pragma: no cover - 子类实现
        raise NotImplementedError

    def parse(self, payload: Any) -> list[RawItem]:  # pragma: no cover - 子类实现
        raise NotImplementedError

    def finalize(self, items: list[RawItem]) -> list[RawItem]:
        """统一兜底：补 source_id、清洗标题、去空、去重。

        放在基类里而不是每个适配器各写一遍，是为了避免"某个源忘了去重"
        这种难以复现的脏数据问题。
        """
        seen: set[str] = set()
        out: list[RawItem] = []
        for item in items:
            if not item.source_id:
                item.source_id = self.id
            item.title = clean_title(item.title)
            if len(item.title) < 2:
                continue
            key = item.title
            if key in seen:
                continue
            seen.add(key)
            item.url = absolutize(item.url, self.homepage)
            out.append(item)
        if not out:
            raise EmptyResultErr("解析成功但 0 条有效条目")
        return out


def run_source(src: Source, session: requests.Session, payload: Any = _MISSING) -> SourceResult:
    r"""执行一个源，把任何异常收敛成 SourceResult。

    payload 传值时走 fixtures 离线模式（不联网）。
    """
    started = time.monotonic()
    result = SourceResult(id=src.id, name=src.name, tier=src.tier)
    try:
        data = payload if payload is not _MISSING else src.fetch(session)  # type: ignore[assignment]
        result.raw_payload = data
        result.stage = "parse"
        items = src.parse(data)
        result.stage = "normalize"
        items = src.finalize(items)
        result.items = items
        result.ok = True
        result.stage = "done"
    except SourceError as exc:
        result.ok = False
        result.stage = exc.stage
        result.kind = exc.kind
        result.http_status = exc.http_status
        result.error = str(exc) or exc.kind
    except Exception as exc:  # 兜底：适配器自身 bug 也要可见，不能静默
        result.ok = False
        result.stage = "unknown"
        result.kind = "Unexpected"
        result.error = f"{type(exc).__name__}: {exc}"
    result.ms = int((time.monotonic() - started) * 1000)
    note = getattr(src, "last_note", None)
    if note:
        result.note = note
        src.last_note = None  # 用完即清，避免状态跨轮残留
    return result