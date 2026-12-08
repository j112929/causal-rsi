# 检索诊断 v2

[中文报告](report.md) · [协议](../../protocols/retrieval-diagnostics-v2/protocol.md) · [分阶段预算](budget.json) · [逐前缀输入审计](input-audit.json)

**新增真实模型调用0。** 新条件真实答案NOT RUN。旧v1协议/报告/归档保持原样；v1默认条件仍为七个，新v2为八个，输出独立。共享运行器已修复预算暂停，旧JSONL可用新版分析器读取；历史执行proof不能绕过新源码/plan身份校验。

## 离线重建

```bash
uv sync --locked --extra pilot
export MPLCONFIGDIR=/tmp/causal-mpl
export XDG_CACHE_HOME=/tmp/causal-cache
DIAG_V2_ROOT=artifacts/my-retrieval-diagnostics-v2
uv run python scripts/diagnose_retrieval_v2.py --output "$DIAG_V2_ROOT" prepare
uv run python scripts/diagnose_retrieval_v2.py --output "$DIAG_V2_ROOT" validate
uv run python scripts/diagnostics_pause_probe.py --root "$DIAG_V2_ROOT"
uv run python scripts/diagnose_retrieval.py --output "$DIAG_V2_ROOT" baseline
uv run python scripts/report_retrieval_v2.py --root "$DIAG_V2_ROOT"
uv run pytest -q tests/diagnostics
```

暂停探针使用明确标记的mock计量，禁止socket网络连接；首次探针在空输出目录运行，其mock费用不是真实USD。真实历史前缀+fixture回答也不是真实诊断结果。当前已验证目录：artifacts/retrieval-diagnostics-v2-verified。

## 待另行明确授权：先Oracle和原流程

第一阶段5条件：750次主运行答案调用，投影$0.53275、全部两次尝试预留界$4.2144；可选2题smoke增加30调用，投影$0.02010、预留界$0.16858。建议第一阶段授权累计总额至多$4.50，分成smoke $0.20与main $4.30；这些额度当前均未获授权。

```bash
# 仅在明确批准上述新增预算、核查价格之后使用，key由安全环境注入。
DIAG_V2_SMOKE=artifacts/my-retrieval-diagnostics-v2-smoke
mkdir -p "$DIAG_V2_SMOKE"
cp -R "$DIAG_V2_ROOT/plan" "$DIAG_V2_SMOKE/plan"
uv run python scripts/diagnose_retrieval_v2.py --output "$DIAG_V2_SMOKE" run \
  --phase oracle --backend real --approve-new-paid --budget-usd 0.20 --limit-questions 2 \
  --validation "$DIAG_V2_ROOT/offline/validation.json"
uv run python scripts/diagnose_retrieval_v2.py --output "$DIAG_V2_SMOKE" analyze \
  --raw-dir "$DIAG_V2_SMOKE/real-oracle/raw"
# smoke执行/格式/身份/计量检查通过后，按冻结设计运行；不按准确率选择是否继续。
uv run python scripts/diagnose_retrieval_v2.py --output "$DIAG_V2_ROOT" run \
  --phase oracle --backend real --approve-new-paid --budget-usd 4.30 \
  --validation "$DIAG_V2_ROOT/offline/validation.json"
uv run python scripts/diagnose_retrieval_v2.py --output "$DIAG_V2_ROOT" analyze \
  --raw-dir "$DIAG_V2_ROOT/real-oracle/raw"
```

若预算暂停，同一目录/phase/plan重新执行即可继续；`--budget-usd`是该目录已花费及预留都计入的**累计上限**。要提高上限必须先取得新增明确批准，再传入新的累计cap；budget_history保留每次变化。不是“再给这么多”或新开目录规避已花费。原始pause/resume事件和耗时保留，未知尝试不自动重发。不得把旧$20授权用于本阶段。

## 可选第二阶段：重排需单独批准

词汇重排器未调参，也未预设提升。主运行450调用投影$0.40004、预留界$2.52864；可选smoke再18调用投影$0.01505、预留界$0.10115。若明确批准第二阶段合计上限$2.70，可分smoke $0.12和main $2.58。**不会由第一阶段自动启动。**

```bash
uv run python scripts/diagnose_retrieval_v2.py --output "$DIAG_V2_SMOKE" run \
  --phase rerank --backend real --approve-new-paid --budget-usd 0.12 --limit-questions 2 \
  --validation "$DIAG_V2_ROOT/offline/validation.json"
uv run python scripts/diagnose_retrieval_v2.py --output "$DIAG_V2_ROOT" run \
  --phase rerank --backend real --approve-new-paid --budget-usd 2.58 \
  --validation "$DIAG_V2_ROOT/offline/validation.json"
uv run python scripts/diagnose_retrieval_v2.py --output "$DIAG_V2_ROOT" analyze \
  --raw-dir "$DIAG_V2_ROOT/real-rerank/raw"
```

两阶段main不共享下游答案。每阶段的smoke与main重复两题已另计。provider缓存usage照实记录，不能保证关闭缓存；投影不是账单，也不是实际全agent运行成本。历史前缀费用$0.0730816是旧研究$1.1898816的一部分，不重复计费，也不相加。

## 分析输出与解释

raw保留原答案/评分依据/失败/usage/成本/参数/事件；analysis.json含progress、usage_cost、groups、per_prefix_records、contrasts、paired_diagnostics。未完成时整体/逐题汇总准确率为null、效果差值为空；已观察终止任务原始计数与每次答案保留。paused_budget不计答错或失败。旧缺耗时/usage的记录显式未知，total_seconds/token total为null，已知部分另列。

逐前缀本地输入与证据token、文档数、可见性、打包损失、阻断和配对长度差在input-audit.json；真实调用后provider usage独立于本地估计。三个budget条件称**相同上限比较**，并不等长；不使用无关填充。no-notes保留query原始序列化及其余消息，但移除操作仍包含长度变化；clean的整体历史清理不能归因为错误笔记。Oracle非严格能力上界。

旧50题仅探索，重复前缀按问题汇总。支持句可见/EM错误是自动事实，不是人工确认推理失败。当前不输出未经统计资格验证的确认性区间或等价结论；选择机制后须另冻结方案在独立新题确认。
