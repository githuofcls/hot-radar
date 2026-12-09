"""打分。

核心思想：**不按「全网总热度」排序，而是按「平台热度 + 严肃来源覆盖数」排序。**

原因很直接：娱乐事件在微博/抖音能轻松刷出几百万热度，但在严肃媒体上
几乎没有覆盖。所以 serious 这一维天然把娱乐压在下面——即使词库漏了一条，
它也上不了头部。这是结构性防线，比不停加词稳得多。
"""

from __future__ import annotations

from collections import Counter

from .cluster import Cluster
from .normalize import Entry, event_id, normalize_title, to_dt


def raw_heat(entry: Entry) -> float:
    """没有热度值时用名次反推一个单调值，保证不同源之间可比较。"""
    if entry.item.heat is not None and entry.item.heat > 0:
        return float(entry.item.heat)
    rank = entry.item.rank or 50
    return max(1.0, 100.0 - rank * 1.5)


def _pick_title(entries: list[Entry], scores: dict[int, float]) -> Entry:
    def key(entry: Entry):
        return (1 if entry.serious else 0, scores[id(entry)], len(entry.item.title))

    return max(entries, key=key)


def finalize_events(
    clusters: list[Cluster],
    cfg: dict,
    per_source_max: dict[str, float],
    prev_heat: dict[str, float],
) -> list[dict]:
    platform_weight = float(cfg.get("platform_weight", 0.8))
    serious_weight = float(cfg.get("serious_weight", 0.2))
    serious_cap = max(1, int(cfg.get("serious_cap", 3)))

    events: list[dict] = []
    for cluster in clusters:
        entries = cluster.entries
        # 同一源在同一事件里可能出现多条，只保留最有信息量的一条
        by_source: dict[str, Entry] = {}
        for entry in entries:
            current = by_source.get(entry.source_id)
            if current is None or raw_heat(entry) > raw_heat(current):
                by_source[entry.source_id] = entry

        norm: dict[int, float] = {}
        for entry in by_source.values():
            top = per_source_max.get(entry.source_id) or raw_heat(entry)
            # 线性归一化：对数会把名次差距压平（第 30 名还有 0.94 分），
            # 导致"源条数多"而不是"内容热"决定排名——实测踩过。
            norm[id(entry)] = min(1.0, raw_heat(entry) / top) if top > 0 else 0.0

        platform_norm = max(norm.values()) if norm else 0.0
        serious_count = len({e.source_id for e in by_source.values() if e.serious})
        # serious 只在「多源严肃覆盖」时才加分：
        # 单一严肃源并不比单一非严肃源更可信，真正压住娱乐的是"多家严肃媒体同时报道"。
        # 之前无差别加分导致 150 条严肃源把 141 条社会热搜整体挤出前 60（实测踩过）。
        serious_ratio = min(serious_count, serious_cap) / serious_cap if serious_count >= 2 else 0.0

        heat = round(100.0 * (platform_weight * platform_norm + serious_weight * serious_ratio), 1)

        lead = _pick_title(list(by_source.values()), norm)
        serious_entries = [e for e in by_source.values() if e.serious]
        category = Counter(e.category for e in (serious_entries or list(by_source.values()))).most_common(1)[0][0]

        first_seen = min(to_dt(e.item.published_at) for e in entries).isoformat(timespec="seconds")
        eid = event_id(cluster.anchor_title or lead.item.title)

        prev = prev_heat.get(eid)
        if prev is None:
            trend = "new"
        elif heat - prev >= 3:
            trend = "up"
        elif prev - heat >= 3:
            trend = "down"
        else:
            trend = "flat"

        sources = [
            {
                "sourceId": entry.source_id,
                "sourceName": entry.source_name,
                "title": entry.item.title,
                "url": entry.item.url,
                "heat": entry.item.heat,
                "rank": entry.item.rank,
                "serious": entry.serious,
            }
            for entry in sorted(by_source.values(), key=lambda e: (not e.serious, -norm[id(e)]))
        ]

        summary = next(
            (
                entry.item.summary
                for entry in sorted(by_source.values(), key=lambda e: (not e.serious, -norm[id(e)]))
                if entry.item.summary
            ),
            "",
        )
        events.append(
            {
                "id": eid,
                "title": lead.item.title,
                "summary": summary or "",
                "category": category,
                "sources": sources,
                "sourceCount": len(by_source),
                "seriousSourceCount": serious_count,
                "heat": heat,
                "heatTrend": trend,
                "firstSeenAt": first_seen,
                "updatedAt": None,  # 由 build 统一填，避免各处时间不一致
                "tags": sorted({e.category for e in entries})[:4],
            }
        )

    events.sort(key=lambda e: (-e["heat"], -e["seriousSourceCount"], normalize_title(e["title"])))
    return events