# QA资产锁修复与最小真实实验准备

[中文报告](report.md) · [新协议](../../protocols/paper-study-v2/protocol.md) · [新资产pin](../../configs/paper-study-v2/qa-assets.json) · [分阶段预算](budget.json) · [论文增量草稿](../../paper/manuscript-v2.md)

新身份paper-study-v2；旧条件/题目/数据不变，新输出目录独立。**新增真实模型调用0**。当前唯一待授权阶段是Oracle smoke，不能把旧授权或本计划当作批准。

## 离线重建

```bash
uv sync --locked --extra pilot
export MPLCONFIGDIR=/tmp/causal-mpl
export XDG_CACHE_HOME=/tmp/causal-cache
PAPER_V2=artifacts/my-paper-study-v2
uv run python scripts/paper_study.py --output "$PAPER_V2" budget
uv run python scripts/paper_study.py --output "$PAPER_V2" validate
uv run python scripts/diagnose_retrieval_v2.py --output "$PAPER_V2/oracle" prepare
uv run python scripts/diagnose_retrieval_v2.py --output "$PAPER_V2/oracle" validate
uv run python scripts/diagnostics_pause_probe.py --root "$PAPER_V2/oracle"
uv run python scripts/diagnose_retrieval.py --output "$PAPER_V2/oracle" baseline
uv run pytest -q
```

统一入口也可用`uv run python scripts/paper_reproduce.py --output "$PAPER_V2" --full-checks --prepare-public-data`。最后一个flag仅允许缺少共享资产时从已校验公开数据补齐gzip，不是模型调用，也不更新本pin。若已有manifest/资产被改动，必须恢复原固定文件或发布新的版本/目录；不要为绕过错误随意改pin。

数学可完全不依赖QA检索文件：

```bash
uv run python scripts/paper_study.py --output artifacts/my-numeric-v2 budget --workflow numeric
uv run python scripts/paper_study.py --output artifacts/my-numeric-v2 validate --workflow numeric
```

QA identity中包含lock SHA、实际manifest SHA和语料/索引/问题文件SHA；numeric没有retrieval_assets。proof用identities.qa/numeric分别绑定，run manifest与快照versions同源。加载使用已验证的bytes，不能验证一套文件再加载另一套。旧v1 proof/旧snapshot/旧目录都不迁移。

## 待批准的唯一下一步：Oracle smoke

官网仍列出该模型快照及原费率，但标注Deprecated；实际账户可用性只能在批准后的smoke检查，不自动换模型。仅2题、3prefix、5条件，共30答案调用、最多60 HTTP尝试：费用投影$0.02010，全部尝试预留界$0.16858，请求的累计上限$0.20。当前未批准，不执行以下命令。

```bash
ORACLE_V2="$PAPER_V2/oracle"
ORACLE_SMOKE_V2=artifacts/my-oracle-smoke-v2
mkdir -p "$ORACLE_SMOKE_V2"
cp -R "$ORACLE_V2/plan" "$ORACLE_SMOKE_V2/plan"
# 仅在明确批准本次$0.20后：
uv run python scripts/diagnose_retrieval_v2.py --output "$ORACLE_SMOKE_V2" run \
  --phase oracle --backend real --approve-new-paid --budget-usd .20 --limit-questions 2 \
  --validation "$ORACLE_V2/offline/validation.json"
uv run python scripts/diagnose_retrieval_v2.py --output "$ORACLE_SMOKE_V2" analyze \
  --raw-dir "$ORACLE_SMOKE_V2/real-oracle/raw"
```

key只由环境安全注入。该授权只覆盖smoke，不包括main。smoke只检查执行/身份/格式/计量/恢复/失败处理，不能按准确率挑选是否继续。若模型不可用，报告smoke失败，不自动改模型或启动主实验。

## 后续阶段预算与命令（均另批）

Oracle main：750调用，估计输入947874、输出上限96000，投影$0.53275、单尝试界$2.1072、额外重试$2.1072、合计$4.2144，可另申请cap $4.30。main含smoke两题重做，费用已分开。

```bash
# 只有另获Oracle主运行批准后：
uv run python scripts/diagnose_retrieval_v2.py --output "$ORACLE_V2" run \
  --phase oracle --backend real --approve-new-paid --budget-usd 4.30 \
  --validation "$ORACLE_V2/offline/validation.json"
uv run python scripts/diagnose_retrieval_v2.py --output "$ORACLE_V2" analyze \
  --raw-dir "$ORACLE_V2/real-oracle/raw"
```

再另批QA/math工作流smoke：各28模型调用，旧stage均值投影各约$0.0107、全尝试预留界约$0.1672。独立成本设计：QA40题17280调用，旧usage投影约$6.925、全尝试界$103.3912；数学20题8640调用，投影约$3.4625、全尝试界$51.6956。它们是最大输入/输出+全部重试的保守账本界，不是预计账单，不请求一次批准全研究。

```bash
# 分别在相应阶段明确批准具体cap后；APPROVED_CAP必须是已批准累计上限。
uv run python scripts/paper_study.py --output "$PAPER_V2" run \
  --workflow qa --phase smoke --backend real --approve-new-paid \
  --budget-usd APPROVED_CAP --proof "$PAPER_V2/validation.json"
uv run python scripts/paper_study.py --output "$PAPER_V2" run \
  --workflow numeric --phase smoke --backend real --approve-new-paid \
  --budget-usd APPROVED_CAP --proof "$PAPER_V2/validation.json"
# 更后面才考虑phase design，禁止自动启动。
```

累计cap包含此前已花/未知预留，不是每次调用“再给这么多”。旧$20授权、旧研究$1.1898816及其prefix组件不构成新预算。缓存和未知usage照实记录，价格投影/归一化都不是实际账单；统计资格不足，不声称同精度效率优势/等价。

## 输出、证据与论文

分析继续按版本/backend/phase/运行来源隔离，CLI打印analysis_path。同源可重建，异源不覆盖；旧缺耗时记录为unknown。失败、暂停、重试、缓存与未知费用保留，暂停不计答错或终止失败。完整实验未完成不生成完整准确率/效果差值。

原论文草稿不覆盖为新结果。增量证据状态见claims.md/report.md：工程锁验证完成，所有新真实观察待完成，Oracle机制与同精度优势仍未确认，最终N和统计资格继续阻塞。no-notes包含长度变化，clean清理多类历史，Oracle非能力上界；full有限样本非真值。下一步唯一需要的是本次Oracle smoke $0.20批准。

## 获批后的smoke更新

已完成唯一获批Oracle smoke：30真实调用，usage估价$0.011962，执行可靠性通过。主实验及其他阶段仍未获批/未启动。见[真实smoke报告](oracle-smoke/report.md)；本README前述预算与“未批准”段落保留为调用前执行材料，不代表仍未运行smoke。


## Oracle主实验实际更新

750次真实答案调用已完成，usage估价$0.332056；旧50题探索性结果：top3 34.67%、top8 30.67%、Oracle history 44.67%、no-notes 42.00%、clean 55.33%。见[Oracle主实验报告](/workspace/causal-rsi/docs/paper-study-v2/oracle-main/report.md)。此更新取代前文主实验NOT RUN的当前状态，原准备材料保留为历史记录。没有新增成本效率、统计等价或机制确认主张；其他付费阶段未启动。
