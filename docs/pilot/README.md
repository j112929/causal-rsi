> 后续状态：真实试跑现已完成，见 [真实结果报告](real-report.md)。本文件中的“未运行”及原始预算数字属于调用前的历史记录；smoke 30→36、总数2850→2856的计数勘误详见真实报告。

# Pilot v1 使用与复现

真实模型试验尚未运行。实现与实测离线核对见 [付费运行前报告](preflight-report.md)。先读 [差距审查](gaps.md) 和 [固定协议](../../protocols/pilot-v1.md)。完整默认参数、提示词在 pilot-v1.json / configs/pilot-v1/pilot.yaml；50 个真实问题及答案、500 篇本地候选证据、索引与哈希已随代码提供。

## 安装与离线检查

```bash
uv sync --locked --extra pilot
uv run causal-eval pilot --output artifacts/pilot-offline validate
uv run causal-eval pilot --output artifacts/pilot-offline run --stage main --backend offline
uv run causal-eval pilot --output artifacts/pilot-offline analyze
uv run causal-eval pilot --output artifacts/pilot-budget budget
```

离线模型只返回格式化 fixture，绝不读取 gold，也不代表模型能力或干预效果。完整离线运行验证 300 完整任务、150 公共前缀、900 分支的调度、保存/恢复、去重与成本账本。所有图表明确标注 OFFLINE FIXTURE。

源数据重新下载/准备（免费公共数据，不调用模型）：

```bash
uv run causal-eval pilot prepare
# 可选：prepare --source-parquet /path/to/pinned-validation.parquet
```

prepare 严格检查上游 Parquet SHA256。对已有数据的日常运行只验证本地哈希，不访问网络。

## 获得付费批准后才执行

从环境安全注入 OPENAI_API_KEY，不要把 key 粘贴到仓库或日志。当前会话没有执行这些命令。--approve-paid 是操作人员已经取得授权的显式闸门，不能替代授权本身。

```bash
uv run causal-eval pilot --output artifacts/pilot-real run --stage smoke --backend real --approve-paid --validation artifacts/pilot-offline/validation.json
uv run causal-eval pilot --output artifacts/pilot-real run --stage recovery --backend real --approve-paid --validation artifacts/pilot-offline/validation.json
uv run causal-eval pilot --output artifacts/pilot-real run --stage main --backend real --approve-paid --validation artifacts/pilot-offline/validation.json
uv run causal-eval pilot --output artifacts/pilot-real analyze
```

每一步必须前一步通过。真实 recovery 不要求答案逐字相同，只要求恢复输入状态及调用顺序正确；它同时报告准确率分布差异。预算耗尽时在下次 HTTP 前暂停。重复同一命令续跑不会重复已完成任务/调用；源代码、依赖或协议改变会拒绝使用旧目录。已发生的终止失败不被删除或静默替换。进程中断时无法确认是否已付费的调用不自动重发。

## 原始记录与独立分析

- pilot.sqlite：运行、调用与预算的权威账本；traces.sqlite：复用原 trace schema 的 DAG 事件。
- snapshots/<sha256>.json：完整可验证快照（消息、证据、位置、pending steps、局部 RNG、版本）。
- raw/runs.jsonl：每个预排任务的 ID、题目、prefix、checkpoint、method、arm、kind、状态、原答案、评分依据、到达状态。
- raw/calls.jsonl：每次实际 HTTP 尝试的输入/输出/缓存 token、估算费用、时间、重试、请求标识、完整原始回答；不含 Authorization/key。
- raw/events.jsonl：检索 query/top_k/证据、执行顺序、保存/恢复、大小、耗时与失败。
- raw/manifest.json / checks.json：协议、数据/代码/依赖版本与门禁。

只有调用发生才有 calls 记录，未执行的真实调用不会由 fixture 填充。服务错误正文不记录，避免回显凭据；正常模型原答案与有效 usage 记录。

将 raw 文件夹复制到另一台机器后，无需 API 或 SQLite 即可重建分析：

```bash
uv run causal-eval pilot --output artifacts/rebuilt analyze --raw-dir /path/to/exported/raw
```

analysis/ 包含 analysis.json、report.md、effect_differences.png、costs.png、budget_precision.png。表格区分完整参考、条件 snapshot 效果、方法差值、到达率、执行失败、恢复失败和完整成本。主计划未全部终止时不会生成主 ATE。缺失前缀导致人群不可比时不生成方法差值。只有真实且完整的试跑才能产生正式样本量/预算的探索性推算。

## 检查

```bash
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy src
uv run pytest -q
```

测试使用离线 fixture 与 httpx.MockTransport，并禁止实际 socket 网络连接。涵盖付费门禁、三个边界、状态/顺序一致性、同前缀分支隔离、仅最终 k 改变、丢失内存后的独立前缀重建、HTTP 重试、超时不重发、未知费用预留、按题共同 bootstrap、失败分母、不可比人群阻止比较、缓存 token 计费及公共前缀不重复计费。

真实试跑原始记录、图表及冻结源码见 artifacts/pilot-real/；当前数值报告见 real-report.md。原试验使用冻结源码，预算辅助函数的事后算术修正会改变当前源码hash；如需按原manifest恢复原执行，请使用frozen-source.zip中的代码。常规JSONL再分析不要求源码hash与执行时相同，主要分析算法未改动，原manifest始终保留。
