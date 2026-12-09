# 契约与诊断手册

改任何代码之前先读这一页。目标只有一个：**出问题时能定位到根因，而不是反复试错。**

---

## 1. 产物契约

App 只认这四个文件。**字段只增不改**；改结构必须升 `schema` 并让 App 兼容旧版本。

### meta.json（App 先读它）

| 字段 | 说明 |
|---|---|
| `schema` | 契约版本，当前 1 |
| `version` | 本轮唯一标识，`generatedAt + runId 后 6 位` |
| `scheduledFor` | 本轮「本该」执行的时间（对齐 7/37 分） |
| `generatedAt` | 实际生成时间 |
| `runId` | Actions run id |
| `durationMs` | 本轮耗时 |
| `counts` | raw / afterFilter / events / droppedSoft |
| `sources` | ok / degraded（policy 跳过）/ failed / skipped |
| `filterVersion` | 本轮使用的词库版本 |
| `llm.enabled` / `llm.classified` | 模型兜底是否开启、判了多少条 |
| `stale` | 数据是否已过期（超过 `stale_after_minutes`） |

> **一致性铁律**：`feed.json` 也带 `version`。App 必须校验两个 version 相等，
> 不一致就重新拉。否则会出现「meta 是新的、feed 是旧的」这种最难排查的状态。

### event（feed.json / cat/*.json 内）

| 字段 | 说明 |
|---|---|
| `id` | 稳定事件 id（`evt_` + 归一化标题哈希前 10 位） |
| `title` / `summary` | 代表标题、一句话摘要（可为空） |
| `category` | society / politics / finance / tech / world / industry / health / sports |
| `sources[]` | `sourceId / sourceName / title / url / heat / rank / serious` |
| `sourceCount` | 覆盖来源数 |
| `seriousSourceCount` | 严肃来源覆盖数 |
| `heat` | 0–100 |
| `heatTrend` | new / up / down / flat |
| `firstSeenAt` / `updatedAt` | ISO8601 UTC |
| `tags` | 简单标签 |

### status.json（排查问题全靠它）

- `stage`：`fetch` / `parse` / `normalize` / `done` / `policy` / `cooldown` / `not_due` / `disabled` / `no_fixture`
- `kind`：`Timeout` / `Blocked` / `Upstream` / `ParseError` / `EmptyResult` / `PolicySkip` / `Unexpected`
- `failStreak`、`cooldownUntil`、`lastRunAt`、`lastOkAt`

**stage 和 kind 分开记录，是为了把「网络问题」和「改版问题」区分开**——
这两种病的处置方式完全不同，混在一起就只能瞎试。

---

## 2. 相似度与打分（都经过实测校准，不是拍脑袋）

### 为什么不用 SimHash

实测 251 条真实标题、31375 对：

- SimHash 在中文短标题上**插入一个词就整体错位**，近义标题的汉明距离照样 15+，
  而最近的一对无关标题也是 15 → 等于退化成了精确匹配，事件聚合形同虚设。
- 改用 **bigram 集合 Jaccard**：同一事件 0.35，无关事件 0.29 以下，能分开。

阈值 `jaccard_threshold = 0.35`，时间窗 24 小时，短于 6 字的标题不参与合并。

### 打分

```
heat = 100 * (0.8 * 平台归一化 + 0.2 * min(严肃源数, 3)/3)   # 仅当严肃源数 >= 2
```

两个曾经踩过的坑，写在这里防止再踩：

1. **不要用对数归一化**：会把名次差距压平（第 30 名还有 0.94 分），
   结果变成「源条数多」而不是「内容热」决定排名。用线性。
2. **serious 不能无差别加分**：150 条严肃源条目 vs 141 条社会热搜，
   无差别加分会让社会类整体被挤出前 60。只有「多家严肃媒体同时报道」
   才是可信信号，单一严肃源不该有特权。

---

## 3. 发布闸门（防联动事故）

`build.py` 里有两道闸，**不要绕过**：

1. **无源到期 → 不发布**。否则一轮 `not_due` 空跑会把 `feed.json` 写成 0 条，
   App 看起来像「采集全挂了」——这是最隐蔽的联动事故（实测踩过一次）。
2. **`--only` → 默认不发布**。否则用部分源跑一次就覆盖了全量 feed。
   确实要发布时设 `PUBLISH_PARTIAL=1`。
3. **「没发布」必须告诉 workflow**。`build.py` 通过 `published=true/false` 输出
   给 Actions；上传 artifact 与 deploy 都以它为前提。

   > 这一条是被真实事故逼出来的：发布闸门跳过写产物后，workflow 仍把空的
   > `data/` 上传部署，线上直接变成 **404**，而所有 run 都显示 success。
   > 排查时不能只看 run 结论，要看 `published` 输出与站点实际返回码。

4. **质量闸门**：有源失败、且事件数跌幅超过 `publish_guard.min_ratio`（默认 0.6）时，
   保留上一轮产物，只写 `status.json` 并标记 `hold: true`。

   > 事故来源：4 个 RSSHub 源同时超时（实例限流），流水线"成功"发布了腰斩数据
   > （467 → 274）。用户只会觉得"今天新闻变少了"，没有任何告警——比 404 更隐蔽。

5. **fixtures 回归关卡**：CI 在真实抓取前先跑 `python -m crawler.build --fixtures --check`。
   有 fixture 的源解析失败就直接失败，不会带着坏解析上线。
   改解析必须先本地跑这条，再提交。

---

## 4. 诊断手册（症状 → 先查 → 不要动）

| 症状 | 先查 | 根因候选 | **不要动** |
|---|---|---|---|
| 数据几小时没更新 | `status.runId` 有没有变 | ①没触发（schedule 被禁用/语法错）②触发了但全源失败 ③产物没部署 | 先别改解析、别改 cron |
| 晚 5–20 分钟 | `meta.scheduledFor` vs `generatedAt` | GitHub cron 排队（best-effort） | 别为了准时而改成每分钟 |
| **feed 突然只有 0 条** | 是否 `not_due` 空跑 | 发布闸门被绕过 | 别去改解析 |
| 某源 0 条但 HTTP 200 | `stage=parse` + fixtures | 改版 / 风控返回空 / 过滤全拦 | 别急着换 UA、换代理 |
| 某源 403/429 | `failStreak`、`lastOkAt` | IP 段被拦 / 需 Cookie / 频率超限 | 别在同一轮重试 5 次 |
| App 显示旧数据 | `meta.version` 与本地缓存 | 缓存未失效 / 两个 version 不一致 | 别清数据库 |
| **线上突然 404** | 那一次 run 的 `published` 输出 | 空跑仍上传了空 artifact | 别去改 Pages 设置 |
| 娱乐内容漏进来 | 词库分组命中 | 词库缺词 / 源本身脏 / 聚类误合并 | 别一口气加 50 个词 |
| **社会类消失、只剩科技财经** | 打分权重与 serious 逻辑 | serious 无差别加分 / 对数归一化 | 别去动采集和词库 |

---

## 5. 延迟的四层解法（不要用镜像解决调度）

国内镜像（jsDelivr / ghproxy）解决的是**读产物**，不改变**何时触发**，
也不改变**抓取执行**。用镜像去"修延迟"会引入新问题：jsDelivr 对分支引用
有约 12 小时缓存，你会看到"数据更旧"，还以为是采集坏了。

1. **错峰 cron**：`7,37`，不要 `*/30`
2. **外部触发器**：Cloudflare Workers Cron → `workflow_dispatch`（GitHub cron 留作兜底）
3. **延迟可见**：`scheduledFor` / `generatedAt` 进 meta，App 显示「生成于 X 分钟前」
4. **幂等**：每轮全量覆盖，晚跑只影响新鲜度

Cloudflare Worker 示例：

```js
export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(fetch(
      `https://api.github.com/repos/${env.OWNER}/${env.REPO}/actions/workflows/crawl.yml/dispatches`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${env.GH_TOKEN}`,
          Accept: "application/vnd.github+json",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ ref: "main" }),
      },
    ));
  },
};
```

`GH_TOKEN` 用细粒度 PAT，只给 `Actions: write`。

---

## 6. 有意简化（不是缺陷，别当 bug 修）

| 简化 | 代价 | 为什么不现在做 |
|---|---|---|
| 字符 2-gram，不分词 | 极短标题相似度噪声大 | 少依赖，CI 更稳；已用 min_title_len=6 兜 |
| 单轮贪心聚类，与簇内**所有**成员比相似度 | 多一条长标题时计算量略升 | 只跟「族长」比会把同一事件拆成两张卡（实测踩过） |
| 分类按「源」而不是按「条目」 | 百度热搜的社会/科技混在一起 | v0.2 再做关键词分类 |
| 无热度值时用名次反推 | 不同源之间不完全等价 | 只为排序，不对外发布 |
| 不做历史库 | 无法回看昨天 | v0.2 再说 |

---

## 7. 变更影响面（改之前先看）

| 你要改 | 会影响 | 必须同步做 |
|---|---|---|
| 词库 | 过滤结果 | 升 `filters/entertainment.json` 的 `version` |
| 打分权重 | 排序（不影响数据） | 抽样对比前后 Top20 |
| 事件字段 | App | 升 `meta.schema`，App 兼容旧值 |
| 聚类阈值 | 事件数量 | 用 `--fixtures` 对比前后 `counts.events` |
| 改解析/适配器 | 抓取正确性 | **先跑 `--fixtures --check`**，过了再提交 |
| cron | 触发时机 | 别和外部触发器同时改 |

**一次只改一个变量**。同时改 cron + 镜像 + 解析，出问题时无法归因。

---

## 7.5 供应链

所有 `uses:` 都 pin 到 **commit SHA**（注释里保留版本号），防止上游 tag 被移动后
静默引入新代码。代价是不会自动升级：**升级 Action 需要手动改 SHA**，
改之前先看该版本的 release notes。

---

## 8. 实测台账（2026-12-08，本地一轮）

| 现象 | 实测证据 | 根因 | 处置 |
|---|---|---|---|
| B 站 0 条 | `data` 下只有 `trending`，没有 `result` | 接口改版 | parse 兼容 `trending.list` + 旧 `result` |
| 华尔街见闻连接失败 | `api-one.wallstcn.com` 无 DNS 记录；`api-one-wscn.awtmt.com` 200 | 官方域名迁移 | 主用新域名，旧域名留作兜底 |
| 事件数 = 条目数 | 251 条、31375 对，最近距离 15 且内容无关 | SimHash 对短标题错位 | 改 Jaccard 0.35 |
| 空跑覆盖 feed | 一轮 `not_due` 后 feed 变 0 条 | 缺发布闸门 | 加「无到期不发布」 |
| 社会类被挤没 | 前 60 只有 3 条 society | serious 无差别加分 + 对数归一化 | 改为多源严肃才加分 + 线性 |
| 同一事件出现两张卡 | 两条标题只差后半句 | 聚类只跟簇内第一个成员比 | 改为与所有成员比、取最高分 |
| 时政/国际分类永远空 | 没有源的 category 是 politics/world | 分类靠「源」而不是「条目」 | 启用实测可用的 RSSHub 源，别硬编码分类 |
| **列表突然变短、但 run 全绿** | `meta.counts.events` 与上一轮对比 | 部分源失败仍发布了缩水数据 | 别以为"没报错就是正常" |

### 已知待办（不假装已完成）

- **微博子榜参数未配置**：`status` 显示 `policy` 是**故意跳过**，不是故障。
  需要 `WEIBO_BAND_ID` 或 Cookie 才能取到「要闻/社会」。
- **RSSHub 四个 T2 路由未验证**：默认关闭，先本地 `--probe` 通过再开。
- **词库有漏网**：抽查发现「麻枝准讣告」这类 ACGN 人名新闻未被词库拦住，
  属于词库边界问题（需人名库或开 LLM 兜底），已登记，不临时加词硬堵。
- **JSON 产物未进 git**：走 Pages artifact 部署，所以 jsDelivr 兜底不可用，
  App 端 fallback 应指向 Cloudflare Worker 反代或自定义域。