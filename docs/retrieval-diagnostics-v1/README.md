# 检索诊断 v1

[中文诊断报告](report.md) · [输入与打包审计](input-packing-report.md) · [版本化协议](../../protocols/retrieval-diagnostics-v1/protocol.md) · [预算](budget.json)

本版本复用旧pilot的50题/150个after_read前缀，以及原500段本地语料，不使用confirmation-v2的大语料。它是已见题的探索诊断；新Oracle/重排真实答案全部 **NOT RUN**。新增付费调用 **0**。完整测试91项通过（含10项诊断测试），Ruff与mypy通过。

## 离线复现

从仓库根目录运行，需已有的real-evidence.zip（已在仓库内）。不需要API key。

```bash
uv sync --locked --extra pilot
export MPLCONFIGDIR=/tmp/causal-mpl
export XDG_CACHE_HOME=/tmp/causal-cache
DIAG_ROOT=artifacts/my-retrieval-diagnostics-v1
uv run python scripts/diagnose_retrieval.py --output "$DIAG_ROOT" baseline
uv run python scripts/diagnose_retrieval.py --output "$DIAG_ROOT" prepare
uv run python scripts/diagnose_retrieval.py --output "$DIAG_ROOT" validate
uv run python scripts/diagnose_retrieval.py --output "$DIAG_ROOT" report
uv run python scripts/retrieval_diagnostics_inputs.py --plan "$DIAG_ROOT/plan"
uv run pytest -q tests/diagnostics
```

`report`从保存结果重建docs/retrieval-diagnostics-v1/report.md和图表。已完成计划在identity不变时直接复用，不重新生成计时或改写plan hash。代码/数据/config变化必须使用新版本与输出目录。不要覆盖旧真实结果或删除失败任务。

当前交付实测目录为artifacts/retrieval-diagnostics-v1-verified。baseline含1200条真实历史答案重建、50题逐题变化、150对分支变化、标签分母与重叠，以及24个人工复核条目（全部未确认）。plan含1050个待执行请求；offline含42个fixture任务及其去重记录，不能当真实诊断答案。

## 真实执行：需先取得新增明确批准

完整50题：1050次答案调用，约1,562,430本地输入token估计，输出最多134,400 token，无缓存折扣且按输出上限投影约$0.8400。全部尝试的账本预留界约$5.9002。可选2题smoke另增加42次调用，完整+smoke投影约$0.8717、预留界约$6.1362。费率沿用旧配置，运行前需复核；是usage估价而非账单，缓存不能保证关闭。

以下是待批准后的命令示例：明确批准合计$6.25预算后，smoke上限$0.25、主运行上限$6.00。代码不识别旧$20授权，也不会因环境已有key而自动运行。`--approve-new-paid`必须代表本阶段已获批准。

```bash
# OPENAI_API_KEY 仅由安全环境配置注入；不要写入命令或日志。
DIAG_SMOKE_ROOT=artifacts/my-retrieval-diagnostics-v1-smoke
mkdir -p "$DIAG_SMOKE_ROOT"
cp -R "$DIAG_ROOT/plan" "$DIAG_SMOKE_ROOT/plan"
uv run python scripts/diagnose_retrieval.py --output "$DIAG_SMOKE_ROOT" run \
  --backend real --approve-new-paid --budget-usd 0.25 --limit-questions 2 \
  --validation "$DIAG_ROOT/offline/validation.json"
uv run python scripts/diagnose_retrieval.py --output "$DIAG_SMOKE_ROOT" analyze \
  --raw-dir "$DIAG_SMOKE_ROOT/real/raw"

# 检查smoke是否有API/格式/预算失败，再执行完整运行；不按效果选择是否继续。
uv run python scripts/diagnose_retrieval.py --output "$DIAG_ROOT" run \
  --backend real --approve-new-paid --budget-usd 6.00 \
  --validation "$DIAG_ROOT/offline/validation.json"
uv run python scripts/diagnose_retrieval.py --output "$DIAG_ROOT" analyze \
  --raw-dir "$DIAG_ROOT/real/raw"
```

同一run命令可断点续跑，manifest/plan hash/预算一致才允许复用目录。完成/终止失败/阻断任务去重；API超时或未知付费尝试不自动重发。原始答案、评分依据、usage、cached token、费用、请求参数、失败和重试均在real/raw。分析只读JSONL，不需要API或SQLite。

可选smoke与主运行重复2题的费用已单列，不能遗漏。前缀是历史沉没成本；增量答案预算不能称为新的完整agent运行成本。local_latency记录的是prepare中分摊的恢复/检索/重排/打包开销与答案wall time，scope明确，不能把它们误当重复执行的工具调用。

## 统计与机制限制

按问题聚类汇总，三条前缀不作独立样本。主要探索比较为budget_rerank3−budget_top3；Oracle清理历史和original top8−top3为次要探索比较。现有统计门禁未对这些比较完成资格验证，因此不输出确认性置信区间/等价结论。代码只输出点估计和分母；fixture始终独立标注。

Oracle仅使用支持位置和原始正文。正常检索/重排没有gold或支持标签入口。支持句可见只是确定性文本检测，不等于推理充分。人工复核允许多标签和无法确定；目前桥接实体、错误查询/笔记、推理错误均未获人工确认。只有新真实Oracle/重排结果完成后，才能按报告中的决策表选择下一步候选机制，并在独立新题上确认。

补充输入审计是明确分离的事后分析，不改冻结执行代码或请求。首版词汇重排的最终完整支持句可见率37.33%，低于budget_top3的44%；因此当前不推广重排，优先等待Oracle历史对照的真实答案。输入可见率不等同答案准确率。
