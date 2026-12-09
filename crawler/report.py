"""控制台读数：只读 data/status.json，不联网。"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def main() -> int:
    try:
        status = json.loads((DATA / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print("[report] 还没有 data/status.json，先跑一次 build")
        return 0

    meta = {}
    try:
        meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass

    print(f"[report] generatedAt={status.get('generatedAt')} version={status.get('version')}")
    if meta:
        print(f"[report] events={meta.get('counts', {}).get('events')} stale={meta.get('stale')} sources={meta.get('sources')}")
    for s in status.get("sources", []):
        mark = "OK " if s.get("ok") else "ERR"
        print(
            f"  {mark} {s.get('id', '?'):<10} tier={s.get('tier', '?'):<3} stage={s.get('stage', '?'):<10} "
            f"items={s.get('items', 0):<3} fail={s.get('failStreak', 0)} "
            f"cool={s.get('cooldownUntil') or '-'} note={s.get('note') or '-'}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())