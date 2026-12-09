"""过滤规则：白名单豁免 → 黑名单分组 → LLM 兜底。

三层顺序不是随意定的：
1. 先看豁免词（否则「结婚登记全国通办」这种政策会被娱乐词库误杀）
2. 再看黑名单分组
3. 剩下的 unknown 才交给 LLM——这样 LLM 调用量最小，成本可控

词库是可迭代的（filters/entertainment.json），版本号会写进 meta.json，
方便判断「这轮数据用的是哪版词库」。
"""

from __future__ import annotations

import json
import re
from pathlib import Path


class Rules:
    def __init__(self, path: str | Path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self.version = str(data.get("version", "0"))
        self.exempt = [re.compile(p) for p in data.get("exempt", [])]
        self.groups: list[tuple[str, re.Pattern]] = []
        for group, patterns in (data.get("groups") or {}).items():
            for pattern in patterns:
                self.groups.append((group, re.compile(pattern)))

    def verdict(self, title: str) -> tuple[str, str]:
        """返回 (label, rule)。label: hard / soft / unknown。"""
        for rx in self.exempt:
            if rx.search(title):
                return "hard", "exempt"
        hits = sorted({group for group, rx in self.groups if rx.search(title)})
        if hits:
            return "soft", "soft:" + ",".join(hits)
        return "unknown", ""

    def explain(self, title: str) -> dict:
        label, rule = self.verdict(title)
        return {"label": label, "rule": rule, "version": self.version}