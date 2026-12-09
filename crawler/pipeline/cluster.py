"""事件聚类：把「同一件事的多条报道」合并成一张卡片。

相似度用 bigram 集合 Jaccard（实测校准阈值 0.35），时间窗 24 小时。

**与族长比 → 与所有成员比**
早期版本只拿候选项和「簇的第一个成员」比较，结果同一事件只要有一条标题
多了半句（例如「全国铁路12月28日起实行新的列车运行图」vs 同一句后面加
「，同步实施动车组列车车次变更」），就会被判成新事件，出现两张重复卡片。
现在改为和簇内**所有**已合并成员比，取最高相似度——代价是 O(簇数×成员数)，
在几百条的规模下完全可以接受。

有意简化：单轮贪心，不做层次聚类，也不回溯重组。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from .normalize import Entry, bigrams, jaccard, to_dt


@dataclass
class Cluster:
    entries: list[Entry] = field(default_factory=list)
    members: list[tuple[set[str], datetime]] = field(default_factory=list)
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
        short = len(entry.item.title) < min_title_len

        best: Cluster | None = None
        best_sim = 0.0

        if not short:
            for cluster in clusters:
                sim = 0.0
                for member_grams, member_time in cluster.members:
                    hours = abs((moment - member_time).total_seconds()) / 3600.0
                    if hours > window_hours:
                        continue
                    score = jaccard(grams, member_grams)
                    if score > sim:
                        sim = score
                if sim >= threshold and sim > best_sim:
                    best = cluster
                    best_sim = sim

        if best is not None:
            best.entries.append(entry)
            best.members.append((grams, moment))
        else:
            clusters.append(
                Cluster(
                    entries=[entry],
                    members=[(grams, moment)],
                    anchor_title=entry.item.title,
                )
            )
    return clusters