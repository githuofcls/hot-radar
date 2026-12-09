# hot-radar

去娱乐化的全网热点聚合器。采集端跑在 GitHub Actions（零成本、出口 IP 天然轮换），
阅读端读静态 JSON，App 只做展示与个性化过滤。

**线上数据**：https://githuofcls.github.io/hot-radar/
**仓库**：https://github.com/githuofcls/hot-radar

```
采集端（无头）          →  静态产物  →  阅读端
GitHub Actions cron        Pages CDN     Android App
  fetch → parse
  filter → cluster
  score → write
```

## 快速开始（本地）

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# 1) 先探测连通性，不写产物
python -m crawler.build --probe

# 2) 只跑两个源，看真实产出（--only 默认不发布，避免覆盖全量）
python -m crawler.build --only zhihu,baidu --probe

# 2b) 强制跑一轮并发布产物（本地调试用）
python -m crawler.build --force

# 3) 看状态
python -m crawler.report

# 4) 离线回归（改解析后必跑）
python -m crawler.build --fixtures
```

**已实测通过（2026-12-08 本地）**：zhihu 30 / baidu 51 / bilibili 20 /
36kr 50 / wallstcn 30 / ithome 60 / sspai 10，共 251 条 → 过滤 247 → 事件 247。

## 上线三件事

1. 推到 GitHub（**建议公开仓库**：Actions 公开仓库不限时长）
2. 仓库 Settings → Pages → Source 选 **GitHub Actions**
3. 需要的话加 secrets / vars：
   - `WEIBO_BAND_ID`（vars）或 `WEIBO_COOKIE`（secrets）
   - `LLM_API_BASE` / `LLM_API_KEY`（secrets）、`LLM_MODEL`（vars），
     并在 `config/settings.json` 里把 `llm_filter.enabled` 改成 true

## 加一个源

1. `crawler/sources/xxx.py`：只实现 `fetch()` 和 `parse()`
2. `crawler/sources/__init__.py` 里登记
3. 需要时在 `config/sources.json` 覆盖 `enabled` / `every_minutes`
4. 首次接入先跑 `--probe`，通了再开

## 目录

```
.github/workflows/   crawl（抓取+部署）、heartbeat（防 60 天停用）
config/              settings.json（权重/熔断）、sources.json（开关）
crawler/
  _base.py           契约层：异常分类、HTTP、RawItem、run_source
  sources/           每个源一个适配器
  pipeline/          归一化、过滤、LLM 兜底、聚类、打分
  fixtures/          真实响应样本，离线回归用
  build.py           入口
  report.py          控制台读数
data/                产物（meta / feed / cat / status）
filters/             娱乐词库（含豁免词）
docs/CONTRACT.md     字段契约 + 诊断手册（**改代码前先读**）
```