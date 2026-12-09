"""构建入口：抓取 → 过滤 → 聚类 → 打分 → 产物。

产物就是 App 唯一的数据源：
  meta.json    本轮元数据（App 先读它，决定要不要拉 feed）
  feed.json    今日要闻（事件卡）
  cat/*.json   分类榜
  status.json  每源健康度（排查根因靠它）
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from ._base import _MISSING, SourceResult, run_source
from .pipeline import cluster as cluster_mod
from .pipeline import filter_rules, llm_filter, score
from .pipeline.normalize import Entry
from .sources import all_sources

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CONFIG = ROOT / "config"
FILTERS = ROOT / "filters"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

ARTIFACT_LIMIT = 60


# ---------------------------------------------------------------- 小工具


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def dump_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


def set_output(name: str, value: str) -> None:
    """把「这轮有没有真的发布」告诉 workflow。

    为什么必须有：发布闸门会跳过写产物，但 artifact 部署仍然会把空的 data/
    传上去，线上直接变 404。所有 run 都显示 success，极难发现。
    """
    path = os.getenv("GITHUB_OUTPUT")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"{name}={value}\n")
    except OSError:
        pass


def apply_overrides(src, overrides: dict):
    rule = overrides.get(src.id) or {}
    if "enabled" in rule:
        src.enabled = bool(rule["enabled"])
    if "every_minutes" in rule:
        src.every_minutes = int(rule["every_minutes"])
    return src


def scheduled_slot(now: datetime) -> datetime:
    """本轮「本该」执行的时间，对齐 7/37 分。

    必须取**已经过去**的那个槽位。旧实现只判断 minute<37 → 7，
    在 00:00–00:06 这种时刻会返回「本小时 07 分」——一个未来的时间，
    于是 meta.scheduledFor > generatedAt，延迟判断直接失真。
    """
    if now.minute >= 37:
        return now.replace(minute=37, second=0, microsecond=0)
    if now.minute >= 7:
        return now.replace(minute=7, second=0, microsecond=0)
    previous = now - timedelta(hours=1)
    return previous.replace(minute=37, second=0, microsecond=0)


def in_cooldown(prev: dict, now: datetime) -> bool:
    until = prev.get("cooldownUntil")
    if not until:
        return False
    try:
        return datetime.fromisoformat(until.replace("Z", "+00:00")) > now
    except ValueError:
        return False


def should_hold_publish(prev_events: int, new_events: int, failed: int, min_ratio: float) -> bool:
    """数据明显缩水、且确实有源失败时，宁可保留上一轮产物。

    为什么需要：多个源同时超时（RSSHub 限流）时，流水线会"成功"发布一份
    只有一半内容的数据。用户看到的是列表变少，却没有任何告警——比 404 更隐蔽。
    只有在「有失败」且「跌幅超过阈值」时才拦截，避免误伤正常的数量波动。
    """
    if prev_events <= 0 or failed <= 0:
        return False
    return new_events < prev_events * min_ratio


def is_due(src, prev: dict, now: datetime) -> bool:
    last = prev.get("lastRunAt")
    if not last:
        return True
    try:
        last_dt = datetime.fromisoformat(last.replace("Z", "+00:00"))
    except ValueError:
        return True
    # 留 120 秒抖动余量：GitHub 定时本来就不准，卡太死会误判成"没到期"
    return (now - last_dt) >= timedelta(minutes=src.every_minutes, seconds=-120)


# ---------------------------------------------------------------- 执行


def run_one(src, payload) -> SourceResult:
    with requests.Session() as session:
        return run_source(src, session, payload)


def load_fixture(sid: str):
    path = FIXTURES / f"{sid}.json"
    if not path.exists():
        return _MISSING
    wrapper = load_json(path, {})
    return wrapper.get("payload")


def skipped(src, stage: str, prev: dict) -> SourceResult:
    return SourceResult(
        id=src.id,
        name=src.name,
        tier=src.tier,
        ok=True,
        stage=stage,
        ms=0,
        note=prev.get("note") if prev else None,
    )


# ---------------------------------------------------------------- 状态


ATTEMPT_STAGES = {"done", "init", "parse", "normalize", "fetch", "policy", "unknown"}


def build_status(results: list[SourceResult], prev_srcs: dict, now: datetime, settings: dict) -> list[dict]:
    threshold = int((settings.get("circuit_breaker") or {}).get("fail_threshold", 3))
    cooldown_minutes = int((settings.get("circuit_breaker") or {}).get("cooldown_minutes", 120))
    out = []
    for res in results:
        prev = prev_srcs.get(res.id, {})
        entry = {
            "id": res.id,
            "name": res.name,
            "tier": res.tier,
            "ok": res.ok,
            "stage": res.stage,
            "kind": res.kind,
            "error": res.error,
            "httpStatus": res.http_status,
            "items": len(res.items),
            "ms": res.ms,
            "lastRunAt": prev.get("lastRunAt"),
            "lastOkAt": prev.get("lastOkAt"),
            "failStreak": int(prev.get("failStreak") or 0),
            "cooldownUntil": prev.get("cooldownUntil"),
            "note": res.note,
        }
        if res.stage in ATTEMPT_STAGES:
            entry["lastRunAt"] = iso(now)
            if res.ok:
                entry["lastOkAt"] = iso(now)
                entry["failStreak"] = 0
                entry["cooldownUntil"] = None
            elif res.kind == "PolicySkip":
                pass  # 主动跳过不算故障，不动熔断计数
            else:
                entry["failStreak"] += 1
                if entry["failStreak"] >= threshold:
                    until = now + timedelta(minutes=cooldown_minutes)
                    entry["cooldownUntil"] = iso(until)
        out.append(entry)
    return out


# ---------------------------------------------------------------- 主流程


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="crawler.build")
    parser.add_argument("--only", default=os.getenv("ONLY", ""), help="只跑指定源，逗号分隔")
    parser.add_argument("--fixtures", action="store_true", help="用 fixtures 离线跑，不联网")
    parser.add_argument("--save-fixtures", action="store_true", help="把本轮 payload 存成 fixtures")
    parser.add_argument("--probe", action="store_true", help="只探测连通性，不写产物")
    parser.add_argument("--force", action="store_true", help="忽略到期判断，强制跑（本地调试用）")
    parser.add_argument("--check", action="store_true", help="fixtures 回归：有 fixture 的启用源必须解析成功")
    args = parser.parse_args(argv)

    started = time.monotonic()
    settings = load_json(CONFIG / "settings.json", {})
    overrides = load_json(CONFIG / "sources.json", {})
    prev_status = load_json(DATA / "status.json", {})
    prev_feed = load_json(DATA / "feed.json", {})
    prev_srcs = {s["id"]: s for s in prev_status.get("sources", []) if isinstance(s, dict)}
    prev_heat = {e["id"]: e["heat"] for e in prev_feed.get("events", []) if isinstance(e, dict)}

    sources = [apply_overrides(src, overrides) for src in all_sources()]
    only = {x.strip() for x in args.only.split(",") if x.strip()}
    if only:
        sources = [s for s in sources if s.id in only]

    now = now_utc()
    run_id = os.getenv("GITHUB_RUN_ID") or f"local-{int(started)}"
    results: list[SourceResult] = []
    todo: list[tuple] = []

    for src in sources:
        if not src.enabled:
            results.append(skipped(src, "disabled", prev_srcs.get(src.id, {})))
            continue
        if args.fixtures:
            payload = load_fixture(src.id)
            if payload is not _MISSING:
                todo.append((src, payload))
            else:
                results.append(skipped(src, "no_fixture", prev_srcs.get(src.id, {})))
            continue
        prev = prev_srcs.get(src.id, {})
        if in_cooldown(prev, now):
            results.append(skipped(src, "cooldown", prev))
            continue
        if not args.force and not is_due(src, prev, now):
            results.append(skipped(src, "not_due", prev))
            continue
        todo.append((src, _MISSING))

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(run_one, src, payload): src for src, payload in todo}
        for future in as_completed(futures):
            results.append(future.result())

    if args.save_fixtures:
        for res in results:
            if res.ok and res.raw_payload is not None:
                kind = "text" if isinstance(res.raw_payload, str) else "json"
                dump_json(FIXTURES / f"{res.id}.json", {"kind": kind, "payload": res.raw_payload})

    if args.probe:
        set_output("published", "false")
        _print_probe(results)
        return 0

    # ---- fixtures 回归：改解析后先离线验证，别把坏解析推到线上
    if args.check:
        if not args.fixtures:
            print("[check] --check 需要配合 --fixtures 使用")
            return 2
        checked = [r for r in results if r.stage not in ("no_fixture", "disabled")]
        bad = [r for r in checked if not r.ok]
        print(f"[check] 已校验 {len(checked)} 个源，失败 {len(bad)} 个")
        for r in bad:
            print(f"  FAIL {r.id}: stage={r.stage} kind={r.kind} {r.error or ''}")
        set_output("published", "false")
        return 1 if bad else 0

    # ---- 发布闸门（防"用没到期的空跑覆盖上一轮好数据"）
    # 这是最常见也最隐蔽的联动事故：一轮 not_due 把 feed 写成 0 条，
    # App 端看起来像是"采集全挂了"。
    has_attempts = any(res.stage in ATTEMPT_STAGES for res in results)
    if not has_attempts:
        set_output("published", "false")
        print("[build] 无源到期，跳过发布（保留上一轮产物）")
        _print_probe(results)
        return 0
    if only and not os.getenv("PUBLISH_PARTIAL"):
        set_output("published", "false")
        print("[build] 指定了 --only，默认不发布（避免用部分源覆盖全量 feed；需要时设 PUBLISH_PARTIAL=1）")
        _print_probe(results)
        return 0

    # ---- 过滤
    rules = filter_rules.Rules(
        FILTERS / "entertainment.json",
        drop_digest=bool((settings.get("filter") or {}).get("drop_digest", True)),
    )
    src_map = {s.id: s for s in sources}
    kept: list[tuple[Entry, str, str]] = []
    dropped_rules = 0
    dropped_digest = 0
    for res in results:
        if not res.ok:
            continue
        src = src_map[res.id]
        for item in res.items:
            label, rule = rules.verdict(item.title)
            if label == "digest":
                dropped_digest += 1
                continue
            if label == "soft":
                dropped_rules += 1
                continue
            entry = Entry(
                item=item,
                source_id=res.id,
                source_name=res.name,
                serious=src.serious,
                category=src.category,
            )
            kept.append((entry, label, rule))

    # ---- LLM 兜底（只处理 unknown）
    llm_cfg = settings.get("llm_filter") or {}
    unknown_titles = [entry.item.title for entry, label, _ in kept if label == "unknown"]
    llm_labels = llm_filter.classify(unknown_titles, llm_cfg)
    final: list[Entry] = []
    dropped_llm = 0
    for entry, label, rule in kept:
        if label == "unknown" and llm_labels.get(entry.item.title) == "soft":
            dropped_llm += 1
            continue
        final.append(entry)

    # ---- 聚类 + 打分
    clusters = cluster_mod.build_clusters(final, settings.get("cluster") or {})
    per_source_max: dict[str, float] = {}
    for entry in final:
        value = score.raw_heat(entry)
        if value > per_source_max.get(entry.source_id, 0):
            per_source_max[entry.source_id] = value
    events = score.finalize_events(clusters, settings.get("score") or {}, per_source_max, prev_heat)

    now_s = iso(now)
    for event in events:
        event["updatedAt"] = now_s

    # ---- 质量闸门：源大面积失败导致数据明显缩水时，保留上一轮
    status_sources = build_status(results, prev_srcs, now, settings)
    failed_now = sum(
        1 for r in results if r.stage in ATTEMPT_STAGES and (not r.ok) and r.kind != "PolicySkip"
    )
    min_ratio = float((settings.get("publish_guard") or {}).get("min_ratio", 0.6))
    prev_events_count = len(prev_feed.get("events", []) or [])
    if should_hold_publish(prev_events_count, len(events), failed_now, min_ratio):
        dump_json(
            DATA / "status.json",
            {
                "schema": 1,
                "version": prev_feed.get("version") or "hold",
                "generatedAt": iso(now_utc()),
                "runId": run_id,
                "hold": True,
                "sources": status_sources,
            },
        )
        set_output("published", "false")
        print(
            f"[build] 质量闸门拦截：事件 {len(events)} < 上一轮 {prev_events_count}×{min_ratio:.2f}，"
            f"且有 {failed_now} 个源失败，保留上一轮产物"
        )
        return 0

    # ---- 产物
    suffix = (re.sub(r"[^0-9]", "", run_id)[-6:] or re.sub(r"[^0-9a-zA-Z]", "", run_id)[-6:] or "000000")
    version = f"{now_s}-{suffix}"
    generated = iso(now_utc())

    ok_count = sum(1 for s in status_sources if s["ok"] and s["stage"] in ATTEMPT_STAGES)
    policy = sum(1 for s in status_sources if s["kind"] == "PolicySkip")
    failed = sum(
        1
        for s in status_sources
        if (not s["ok"]) and s["stage"] in ATTEMPT_STAGES and s["kind"] != "PolicySkip"
    )
    skipped_count = sum(1 for s in status_sources if s["stage"] in ("disabled", "not_due", "cooldown", "no_fixture"))

    last_ok = max((s["lastOkAt"] for s in status_sources if s.get("lastOkAt")), default=None)
    stale_after = int(settings.get("stale_after_minutes", 120))
    if last_ok:
        age = (now - datetime.fromisoformat(last_ok.replace("Z", "+00:00"))).total_seconds() / 60.0
        stale = age > stale_after
    else:
        stale = True

    meta = {
        "schema": 1,
        "version": version,
        "scheduledFor": iso(scheduled_slot(now)),
        "generatedAt": generated,
        "runId": run_id,
        "durationMs": int((time.monotonic() - started) * 1000),
        "counts": {
            "raw": sum(len(r.items) for r in results if r.ok),
            "afterFilter": len(final),
            "events": len(events),
            "droppedSoft": dropped_rules + dropped_llm,
            "droppedDigest": dropped_digest,
        },
        "sources": {"ok": ok_count, "degraded": policy, "failed": failed, "skipped": skipped_count},
        "filterVersion": rules.version,
        "llm": {"enabled": bool(llm_cfg.get("enabled")), "classified": len(llm_labels)},
        "stale": stale,
    }

    feed = {"schema": 1, "version": version, "generatedAt": generated, "events": events[:ARTIFACT_LIMIT]}
    # 先写数据文件，最后写 meta：meta 是「提交指针」，它一更新就代表整批可用。
    # 反过来先写 meta，进程中途挂掉会留下「指针指向半成品」的状态。
    dump_json(DATA / "feed.json", feed)

    categories: dict[str, list[dict]] = {}
    for event in events:
        categories.setdefault(event["category"], []).append(event)
    for category, items in categories.items():
        dump_json(
            DATA / "cat" / f"{category}.json",
            {"schema": 1, "version": version, "category": category, "events": items[:30]},
        )
    # 清掉本轮不再出现的分类文件，避免 App 读到过期分类
    for old in (DATA / "cat").glob("*.json"):
        if old.stem not in categories:
            old.unlink()

    dump_json(
        DATA / "status.json",
        {"schema": 1, "version": version, "generatedAt": generated, "runId": run_id, "sources": status_sources},
    )

    # meta 最后写：它是这批数据的「提交指针」
    dump_json(DATA / "meta.json", meta)

    set_output("published", "true")
    _print_summary(meta, status_sources)
    return 0


def _print_summary(meta: dict, status_sources: list[dict]) -> None:
    print(f"[build] ok raw={meta['counts']['raw']} kept={meta['counts']['afterFilter']} events={meta['counts']['events']} stale={meta['stale']}")
    for s in status_sources:
        mark = "OK " if s["ok"] else "ERR"
        print(f"  {mark} {s['id']:<10} stage={s['stage']:<9} items={s['items']:<3} {s['ms']:>5}ms {s.get('note') or ''}")


def _print_probe(results: list[SourceResult]) -> None:
    print("[probe] 连通性探测（不写产物）")
    for res in results:
        print(f"  {res.id:<12} ok={res.ok} stage={res.stage} kind={res.kind} items={len(res.items)} {res.ms}ms {res.error or ''}")


if __name__ == "__main__":
    raise SystemExit(main())