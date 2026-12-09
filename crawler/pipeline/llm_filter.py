"""LLM 兜底分类（可选，默认关闭）。

定位：只处理词库「没命中」的条目，把它判成 hard / soft。
- 批量 20 条一次，成本 ≈ 每天几分钱
- 本地缓存命中即不再调用，同一标题不会重复花钱
- **失败就放行（fail-open）**：模型挂了不等于这条新闻是娱乐，
  宁可多放一条，也不能因为外部依赖抖动把整轮数据吞掉
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import requests

CACHE_PATH = Path(__file__).resolve().parent.parent / "state" / "llm_cache.json"
CACHE_LIMIT = 5000

_SYSTEM = (
    "你是新闻编辑，只做一件事：判断标题属于 hard 还是 soft。"
    "hard = 社会、时政、财经、科技、国际、民生、产业、健康、教育、法治等公共事务；"
    "soft = 明星、娱乐、饭圈、影视综艺、网红八卦、个人私生活、情感绯闻。"
    "拿不准时判 hard。"
)


def _key(title: str) -> str:
    return hashlib.sha1(title.encode("utf-8")).hexdigest()[:16]


def _load_cache() -> dict:
    try:
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_cache(cache: dict) -> None:
    if len(cache) > CACHE_LIMIT:  # 简单裁剪，避免缓存无限增长
        for k in list(cache)[: len(cache) - CACHE_LIMIT]:
            cache.pop(k, None)
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")


def _ask(titles: list[str], cfg: dict) -> list[str] | None:
    base = (os.getenv("LLM_API_BASE") or "").rstrip("/")
    key = os.getenv("LLM_API_KEY") or ""
    model = cfg.get("model") or os.getenv("LLM_MODEL") or ""
    if not base or not key or not model:
        return None

    numbered = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(titles))
    user = (
        f"判断下面 {len(titles)} 条标题的类型。"
        f'只输出一个 JSON 数组，元素为 "hard" 或 "soft"，顺序与编号一致，不要任何解释。\n\n{numbered}'
    )
    payload = {
        "model": model,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": user},
        ],
    }
    try:
        resp = requests.post(
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json=payload,
            timeout=20,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
    except (requests.RequestException, KeyError, ValueError, IndexError):
        return None

    start, end = content.find("["), content.rfind("]")
    if start < 0 or end < 0:
        return None
    try:
        parsed = json.loads(content[start : end + 1])
    except ValueError:
        return None
    if not isinstance(parsed, list) or len(parsed) != len(titles):
        return None  # 长度对不上宁可不用，避免错位打标
    return ["soft" if str(x).strip().lower() == "soft" else "hard" for x in parsed]


def classify(titles: list[str], cfg: dict) -> dict[str, str]:
    """返回 title -> hard/soft。未判定的标题不会出现在结果里（调用方按 hard 处理）。"""
    if not cfg.get("enabled"):
        return {}

    cache = _load_cache()
    result: dict[str, str] = {}
    pending: list[str] = []
    for title in dict.fromkeys(titles):
        cached = cache.get(_key(title))
        if cached in ("hard", "soft"):
            result[title] = cached
        else:
            pending.append(title)

    batch = int(cfg.get("batch") or 20)
    for i in range(0, len(pending), batch):
        chunk = pending[i : i + batch]
        labels = _ask(chunk, cfg)
        if labels is None:
            continue
        for title, label in zip(chunk, labels):
            result[title] = label
            cache[_key(title)] = label

    if pending:
        _save_cache(cache)
    return result