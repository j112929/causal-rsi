# 系统论文研究 v1：复现与执行边界

[研究报告](report.md) · [主张与缺口](claims.md) · [确认候选协议](../../protocols/paper-study-v1/confirmation.md) · [论文草稿](../../paper/manuscript.md) · [分析迁移](analysis-migration.md)

新增真实模型调用 **0**。本轮只完成修复、离线验证、输入/数据、实验设计、预算和草稿。没有填入推测的Oracle、成本曲线或确认结果。

## 统一离线入口

```bash
uv sync --locked --extra pilot
export MPLCONFIGDIR=/tmp/causal-mpl
export XDG_CACHE_HOME=/tmp/causal-cache
PAPER_ROOT=artifacts/paper-study-v1-audited
uv run python scripts/paper_reproduce.py --output "$PAPER_ROOT" --full-checks --prepare-public-data
```

统一入口读取已随代码提供的固定任务列表；--prepare-public-data仅在缺少大语料/索引时允许免费、校验SHA的公开数据下载与重建，不调用模型。重建在独立artifact目录进行，只补齐忽略的gzip资产，不覆盖旧manifest/结果。入口随后生成预算、执行检索与数学fixture smoke、准备/验证Oracle输入；它删除子进程的API key且不接收paid flag。数学fixture始终返回固定表达式，不读取答案，不是模型能力证据。干净检查建立独立/tmp虚拟环境，用uv.lock及本机uv缓存离线安装，不继承当前site-packages，移除key，运行测试和两个工作流fixture；不是无缓存重新下载的声明。

如需从公开原始数据重建任务列表：

```bash
# 免费公开下载，不是模型调用；SHA不匹配拒绝使用。
uv run python scripts/paper_fetch_sources.py --hotpot-output artifacts/paper-study-v1/sources/hotpot.parquet
uv run python scripts/paper_study.py --output "$PAPER_ROOT" prepare \
  --hotpot-source artifacts/paper-study-v1/sources/hotpot.parquet
# 不存在大型QA语料/索引时，按既有固定版本重建，不改变旧数据。
uv run python scripts/paper_fetch_sources.py --build-shared-assets \
  --hotpot-output artifacts/paper-study-v1/sources/hotpot.parquet
```

数据SHA、顺序、排除清单、cohort大小见data/paper-study-v1/manifest.json。排除692个旧开发/规划题；Hotpot为2执行smoke、40设计、6671确认候选，GSM8K为2/20/1297。候选池不是最终N或精度保证。

## 推荐先做的最小真实实验（当前未授权）

先只做Oracle执行可靠性smoke：2题×3prefix×5条件=30答案调用。无缓存折扣按输出上限投影约$0.02010，所有尝试预留界$0.16858，建议独立授权上限$0.20。只检查API/格式/计量/输入可靠性，不看准确率决定是否继续。

之后再明确批准Oracle主运行：750调用，投影$0.53275，预留界$4.2144，建议上限$4.30。smoke两题会在主运行重复，费用已另计。无新批准时下面命令不能运行；已有key/旧$20授权无效。

```bash
ORACLE_ROOT="$PAPER_ROOT/oracle"
ORACLE_SMOKE=artifacts/paper-oracle-smoke
mkdir -p "$ORACLE_SMOKE"
cp -R "$ORACLE_ROOT/plan" "$ORACLE_SMOKE/plan"
# 待新增$0.20明确批准：
uv run python scripts/diagnose_retrieval_v2.py --output "$ORACLE_SMOKE" run \
  --phase oracle --backend real --approve-new-paid --budget-usd .20 --limit-questions 2 \
  --validation "$ORACLE_ROOT/offline/validation.json"
uv run python scripts/diagnose_retrieval_v2.py --output "$ORACLE_SMOKE" analyze \
  --raw-dir "$ORACLE_SMOKE/real-oracle/raw"
# 可靠性检查通过且另获主运行批准后：
uv run python scripts/diagnose_retrieval_v2.py --output "$ORACLE_ROOT" run \
  --phase oracle --backend real --approve-new-paid --budget-usd 4.30 \
  --validation "$ORACLE_ROOT/offline/validation.json"
uv run python scripts/diagnose_retrieval_v2.py --output "$ORACLE_ROOT" analyze \
  --raw-dir "$ORACLE_ROOT/real-oracle/raw"
```

CLI打印analysis_path。输出按version/backend/phase/运行来源隔离，两阶段结果不覆盖。预算cap为该目录累计已花/预留上限，续跑增加cap须再次明确批准；completed任务不重复，未知付费尝试不重发。不完整分析继续可用但完整准确率与效果差值为空。旧记录缺耗时标unknown而非0。

## 第二类工作流与独立成本设计（另行授权）

数学：问题→计划→表达式→安全有理数计算器→回答。两边界均在工具之前；干预为ROUND_HALF_EVEN输出位数，改变数值/格式/长度，未预设效果非零。表达式AST白名单，拒绝调用/属性/幂等代码执行。支持严格JSON/local RNG快照；无外部文件/网络状态恢复。

三个有效基线：full从头执行；ordinary完整JSON公共前缀复用；framework验证快照后复用。ordinary也隔离且实际可运行，二者预期模型调用数相同，不宣称框架API费用胜过普通缓存。框架额外提供版本/内容/执行状态验证、追踪及核算；其CPU/保存恢复开销需计入。

设计矩阵是2个边界×2/4候选×1/3prefix重复；三方法独立生成prefix。C2单元实际追加2候选测量复用增量，另独立执行C4冷启动。不是把单次结果外推成效率曲线。预算见budget.json：历史usage投影只是规划，不能保证新语料/工作流成本或精度。每种工作流smoke另2题，不自动授权design。

```bash
# 只在相应阶段获新增明确预算后；替换APPROVED_CAP为已批准累计上限。
uv run python scripts/paper_study.py --output "$PAPER_ROOT" run \
  --workflow numeric --phase smoke --backend real --approve-new-paid \
  --budget-usd APPROVED_CAP --proof "$PAPER_ROOT/validation.json"
uv run python scripts/paper_study.py --output "$PAPER_ROOT" run \
  --workflow qa --phase design --backend real --approve-new-paid \
  --budget-usd APPROVED_CAP --proof "$PAPER_ROOT/validation.json"
```

可将workflow换numeric、phase换design；各工作流/phase/backend目录独立。真实设计之前另看具体总预算与执行时间，不能沿用Oracle预算。当前confirmation命令显式BLOCKED，N/推断方案/主张未冻结；付费flag不解锁它。

## 费用与许可证

全新prefix、失败、重试、unknown reservations、实际usage/cache、工具、save/restore及加载wall time均保留。追加候选为实测新增后续，不重跑prefix；历史沉没成本另列。共享索引一次重建实测约9.37秒（详见shared-setup.json），joint-campaign按方法1/3分摊；假设standalone首次方案加入完整setup需明确标为重构，不能称三次独立实测。旧研究$1.1898816为历史，不新收费也不抹去。

数据Hotpot CC-BY-SA-4.0、GSM8K MIT与tokenizer MIT分别检查；项目代码根许可证缺失，待所有者决定，不能据数据许可擅自宣称项目MIT。依赖扫描仅metadata inventory，不是完整法律清算。相关工作URL/title/hash及元数据核验范围见paper/references.json。

## 生成材料

- scripts/paper_reproduce.py：固定数据输入、预算、两个workflow及Oracle离线验证。
- scripts/paper_study.py：预算与三基线实际执行器，raw账本/中间状态/保存恢复事件。
- scripts/paper_clean_check.py：清洁环境测试记录。
- protocols/paper-study-v1/confirmation.md：已固定设计与明确待定项。
- paper/manuscript.md：六部分草稿；每张待运行表明确留空并关联生成命令。
- 旧pilot/calibration/diagnostics原始资产原样保留，不以新故事隐藏失败。

附加重建命令：

```bash
uv run python scripts/paper_cost_report.py --raw-dir "$PAPER_ROOT/numeric-offline/raw" \
  --output "$PAPER_ROOT/cost-rebuilt"
uv run python scripts/paper_report.py --root "$PAPER_ROOT"
```

paper_report.py重建当前交付的release目录报告；其他输出目录可直接查看validation/budget/raw。新环境应使用新输出目录，归档中的旧proof是历史证据，不是跨环境可写工作目录。Oracle输入proof依赖环境清单，需本环境prepare/validate。GSM8K的document/工具不是检索证据；两工作流的可控机制不同，不能把其任务准确率当同一总体汇总。

运行时间口径：invocations保留每次setup/任务/首次raw导出的pipeline wall time；累计active运行（含预算续跑）、纯去重检查及全部操作耗时分别列出，不把最后一次调用耗时冒充整个研究。报告渲染开销不在agent pipeline计时内。
