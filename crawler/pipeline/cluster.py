"""事件聚类：把「同一件事的多条报道」合并成一张卡片。

相似度用 bigram 集合 Jaccard（实测校准阈值 0.35），时间窗 24 小时。

为什么需要时间窗：没有它，「某地暴雨」这种词会在几天内被反复误合并。

有意简化（登记在 CONTRACT.md）：单轮贪心聚类，锚点只和簇代表比较。
对热榜这种 24 小时内的事件流足够，且复杂度可控。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from .normalize import Entry, bigrams, jaccard, to_dt


@dataclass
class Cluster:
    entries: list[Entry] = field(default_factory=list)
    anchor_grams: set[str] = field(default_factory=set)
    anchor_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    anchor_title: str = ""


def build_clusters(entries: list[Entry], cfg: dict) -> list[Cluster]:
    window_hours = float(cfg.get("window_hours", 24))
    threshold = float(cfg.get("jaccard_threshold", 0.35))
    min_title_len = int(cfg.get("min_title_len", 6))

    ordered = sorted(entries, key=lambda e: to_dt(e.item.published_at))

    clusters: list[Cluster] = []
    for entry in ordered:
        grams = bigrams(entry.item.title)
        moment = to_dt(entry.item.published_at)

        if len(entry.item.title) < min_title_len:
            clusters.append(Cluster(entries=[entry], anchor_grams=grams,
                                    anchor_time=moment, anchor_title=entry.item.title))
            continue

        placed = False
        for cluster in clusters:
            delta_hours = abs((moment - cluster.anchor_time).total_seconds()) / 3600.0
            if delta_hours > window_hours:
                continue
            if jaccard(grams, cluster.anchor_grams) >= threshold:
                cluster.entries.append(entry)
                placed = True
                break

        if not placed:
            clusters.append(Cluster(entries=[entry], anchor_grams=grams,
                                    anchor_time=moment, anchor_title=entry.item.title))
    return clusters