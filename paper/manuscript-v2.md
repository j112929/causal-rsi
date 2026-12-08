> 后续真实更新：已获单独批准并完成30次Oracle smoke；正文的“新增调用0”描述调用前状态。新结果仅支持执行可靠性，非主实验/机制或效率证明。见[观察记录](observations/oracle-smoke-v2.md)。

# V2增量状态：实际检索资产锁定（无新增真实结果）

本草稿保留v1历史内容，新增工程证据而不补写实证。QA执行身份现在独立固定实际检索manifest、语料和索引的原始bytes SHA，并用于workflow-scoped proof、运行manifest和快照versions；数学工作流不依赖QA检索文件。协调更新语料与manifest仍拒绝旧pin，重新发布资产也不能复用旧proof/快照/原目录。

完整测试114项通过；新8项回归覆盖资产漂移、旧资格拒绝和数学独立性。原始基线可重建、Oracle输入检查、预算暂停/未知请求/分析隔离仍通过。新增真实模型调用为0，Oracle主实验与成本设计结果表继续留空，不主张统计等价或同精度效率优势。

本轮官网模型专页仍列出冻结快照及原费率，但标Deprecated；账户可用性未通过API核验。下一步仅待批准30次Oracle smoke、累计cap $0.20；不自动启动主运行，不换模型。最新增量主张表与执行资格见[paper-study-v2](../docs/paper-study-v2/README.md)。

---

# Verified Snapshot Reuse for Cost-Aware Intervention Evaluation of Agents

**系统论文草稿 / work in progress。新增真实实验尚未运行。** 结果占位不代表已完成；不主张RSI、自我改进或未经验证的统计等价。

## 摘要（待真实独立验证后定稿）

多步agent干预评估常重复执行昂贵的公共前缀。本文研究在明确恢复边界与识别条件下，复用完整可控状态以组织分支实验的系统。系统提供可验证状态、干预后重新执行、分支隔离、逐调用成本账本和问题聚类分析接口。我们将与完整运行及可用的普通前缀复用比较，而不是只与无缓存重复运行比较。已有检索试跑用于可行性与诊断；独立成本/精度与第二工作流真实验证 **待完成**。当前模拟推断校准与精度缺口阻止“误差可靠且稳定省钱”的结论。

## 1. 问题与拟议贡献

研究问题：对同一任务总体的多个下游干预，什么时候snapshot能以更低成本获得满足目标精度的效果估计？什么时候前缀短、候选少、恢复开销或失败使其无益？

拟议系统贡献（需要证据，不宣称新统计定理）：

1. 明确状态契约的可验证snapshot与分支执行工具。
2. 可重建的随机实验调度/失败语义/调用级费用账本。
3. 成本—精度研究设计，含实际可用的普通checkpoint基线。
4. 检索诊断案例与算术工具工作流的适用边界。

只有前两项已有工程/离线证据；后三项中的真实结果尚未完成。RSI、自动模型训练或自动推广配置不在贡献内。

## 2. 相关工作与能力对照

可核验来源与抓取hash见references.json。此表是研究定位，不是证明所有已有系统都缺某项能力。

| 来源 | 已有能力/相关思想 | 本研究必须区分的内容 |
|---|---|---|
| [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence) | 图状态checkpoint/persistence；能力随后端变化 | 普通checkpoint可成为有效基线；不能声称“首次复用前缀” |
| [DMTCP](https://dmtcp.sourceforge.io/) | 用户态进程checkpoint/restart | 进程恢复不等于恢复远端模型API随机状态 |
| [OpenTelemetry traces](https://opentelemetry.io/docs/concepts/signals/traces/) | span/trace观测与关联 | 可观测性不自动给出因果可识别性或恢复契约 |
| [配对设计文献](https://doi.org/10.1214/08-STS274) | 配对/匹配是既有实验设计思想 | 本研究按题配对不是新方法；确认假设需单独论证 |
| [SciPy paired bootstrap](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html) | 共享索引重采样接口 | 不能把软件函数存在当作本任务覆盖率已验证 |
| [Delta Debugging](https://www.debuggingbook.org/html/DeltaDebugger.html) | 系统地缩减诱发失败的输入 | 失败定位与随机干预效果/成本估计不同 |
| [ROME causal tracing](https://arxiv.org/abs/2202.05262) | 模型内部关联定位/干预 | 与agent执行边界干预、状态与API费用范围不同 |
| [ReAct](https://arxiv.org/abs/2210.03629) | 推理与行动交错的agent范式 | 本研究仅固定工作流，不能外推开放式agent |

待完成：系统检索更多同期agent评估/调试工具，核对具体版本与重叠贡献。当前不提出未经系统查新的“首次”或全面优越性主张。Crossref配对文献仅核验元数据，尚需全文审读。

## 3. 系统与恢复／识别假设

### 3.1 状态契约

捕获消息、证据/工具表达式、游标、pending步骤、可控RNG、模型/提示词/数据/代码版本。快照发生在干预之前；每个分支独立恢复并重新执行全部下游，不复用受干预影响的答案。外部可变数据库、浏览器会话、远端模型随机状态不在当前可完全恢复范围内。

LangGraph适配当前只支持静止、严格JSON状态，无pending writes/subgraph等复杂边界；factory负责外部隔离，不是OS沙箱。数学工具只运行安全表达式，不执行任意程序。失败和不满足契约的恢复应阻断，而非继续生成伪结果。

### 3.2 三种有效基线

Full：每分支重新开始。Ordinary：完整JSON前缀缓存、深拷贝并重跑下游，实际可用。Framework：内容/版本/执行位置/RNG检查、恢复追踪和实验账本。ordinary与framework共享核心前缀节省机制，理论模型调用数应相同；不能预设框架比普通缓存更省API费用。额外价值需在恢复验证、可追溯性、错误防护、实验与核算能力及其开销上评估。

故意stale比较只能作为无效设计失败例，不是主要效率优势证据。

### 3.3 因果目标与不确定性

问题为聚类单位；同题多个prefix、候选、方法共享控制需共同保留。真实full有限样本不是oracle。方法差值的联合不确定性需包括full；已知oracle模拟另验证bias/coverage。前置失败改变条件总体时不能静默筛选比较。

## 4. 实验设计

E0 正确性：状态一致、分支隔离、重复恢复、篡改/版本不符、干预后工具重新执行、预算暂停/去重、旧记录未知字段、分析输出隔离。**离线已验证，具体检查见生成报告。**

E1 Oracle探索：旧50题、五条件原top3/top8与history/no-notes/clean。新真实答案 **待授权/待完成**。移除notes包含长度变化；clean改变多类历史；Oracle非能力严格上界。相同输入上限不等于实际等长。

E2 独立成本设计：排除全部692个已开发/保留题，固定新候选序列。2边界×C2/C4×R1/R3，并实际追加候选测量warm增量。三方法独立prefix，平衡方法顺序；全部失败/缓存/费用保留。**真实结果待完成**。

E3 数学工具工作流：GSM8K公开问题，计划→表达式→计算器→回答；干预舍入精度，两个checkpoint。**仅离线fixture完成，真实能力/效率待完成**。

E4 最终确认：主要总体/干预/边界/N/推断方法尚未最终冻结。不得以旧383/600题规划保证精度，不能按观察效果追加到通过。确认命令当前BLOCKED。

## 5. 成本、误差与适用条件

| 表/图 | 当前状态 | 生成入口/原始资产 |
|---|---|---|
| 旧50题pilot效果/组件成本 | 已有探索证据，非独立效率证明 | docs/pilot/real-report.md；experiments/pilot-v1/real-evidence.zip |
| Oracle机制效果 | **待完成**，不填0或推测值 | scripts/diagnose_retrieval_v2.py；未来新raw |
| 三方法独立冷启动/增量费用曲线 | **待完成** | scripts/paper_study.py run --phase design；未来study raw |
| 数学工作流真实效果/费用 | **待完成** | 同上workflow numeric |
| 独立确认成本—精度 | **阻塞** | protocols/paper-study-v1/confirmation.md |
| v2/v3/v4统计校准 | 失败/不足已保留 | docs/confirmation-v2，docs/calibration-v3，docs/calibration-v4 |

首次研究包含prefix及保存恢复开销；增量复用实际新增候选执行；历史沉没成本单列，不相加。provider缓存实记，价格归一化不称真实无缓存。只有达到同一精度标准才比较“达到精度费用”；未达到目标单列，不能只在省钱配置报告准确率。

当前校准结果不是成功故事：v2 14/17场景门禁通过，v3 7/17；v4覆盖保守但600题效果差区间精度未达±2pp。需要更紧的有效推断或承认样本/预算要求与任务池不匹配。

## 6. 检索案例、失败与限制

历史after_read对照中，最终完整支持句可见率44%→66%，EM33.33%→30%；13对由对变错、8对由错变对。它是探索性现象，不是“更多证据必然有害”的因果定律。词汇重排输入可见率下降，故不预设改善。支持句可见但错不自动认定推理失败，需人工复核评分表达、标注、上下文和推理。

限制：单模型快照；公开benchmark训练污染可能；固定工作流；JSON契约；只读/可控工具；API远端状态不可恢复；缓存无法完全控制；稀疏二元推断和精度目标未获资格；可用数据池可能不足；本项目代码许可证缺失待所有者决策。当前不能提交为已证明普遍成本下降且误差可靠的论文。

## 复现与开放材料

统一入口README见docs/paper-study-v1/README.md。依赖由uv.lock锁定；新工作流/输入/预算/原始fixture与版本hash可重建。许可证按代码、Hotpot数据、GSM8K数据、tokenizer和依赖分别审计，不能用数据MIT推断项目代码已MIT。作者须决定项目许可证后再宣称开放源代码可重用。


## Oracle主实验实际更新

750次真实答案调用已完成，usage估价$0.332056；旧50题探索性结果：top3 34.67%、top8 30.67%、Oracle history 44.67%、no-notes 42.00%、clean 55.33%。见[Oracle主实验报告](/workspace/causal-rsi/docs/paper-study-v2/oracle-main/report.md)。此更新取代前文主实验NOT RUN的当前状态，原准备材料保留为历史记录。没有新增成本效率、统计等价或机制确认主张；其他付费阶段未启动。
