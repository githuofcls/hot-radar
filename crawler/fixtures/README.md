# fixtures

这里放**真实响应样本**，用于离线回归。

用法：

```bash
# 把本轮抓到的 payload 存下来（只在源健康时存）
python -m crawler.build --only zhihu,baidu --save-fixtures

# 之后改解析代码，不联网验证有没有改坏
python -m crawler.build --fixtures
```

约定：一个源一个文件 `{source_id}.json`，内容为
`{"kind": "json"|"text", "payload": ...}`。

**改解析必须先跑 `--fixtures`。** 这是"改完上线才发现修坏了"的唯一有效防线。