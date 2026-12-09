"""归一化与相似度。

为什么用「字符 2-gram 集合 Jaccard」而不是 SimHash：
- 实测（251 条真实标题、31375 对）发现 SimHash 对中文短标题不友好：
  插入/删减一个词会让后续所有 2-gram 错位，近义标题的汉明距离照样 15+，
  等于退化成了精确匹配，事件聚合形同虚设。
- 改成集合 Jaccard 后对顺序/插入不敏感：同一事件 0.35，无关事件 0.29 以下。
- 零第三方依赖，不用分词库，CI 里不会因为装不上依赖整条流水线崩掉。

阈值 0.35 是实测校准结果，不是拍脑袋（见 docs/CONTRACT.md）。
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from .._base import RawItem

_PUNCT_RE = re.compile(r"[^\w\u4e00-\u9fff]+")


@dataclass
class Entry:
    item: RawItem
    source_id: str
    source_name: str
    serious: bool
    category: str


def normalize_title(title: str) -> str:
    return _PUNCT_RE.sub("", title or "").lower()


def bigrams(title: str) -> set[str]:
    text = normalize_title(title)
    if len(text) < 2:
        return {text} if text else set()
    return {text[i : i + 2] for i in range(len(text) - 1)}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def event_id(title: str) -> str:
    """稳定的 10 位事件 id：同一标题跨轮不变，App 才能做增量与已读标记。"""
    return "evt_" + hashlib.sha1(normalize_title(title).encode("utf-8")).hexdigest()[:10]


def to_dt(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)