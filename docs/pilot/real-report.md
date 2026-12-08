# 真实 agent 试跑报告 — pilot v1

本报告使用真实模型结果，未用 fixture 答案填充。它是可行性与精度试跑，不是统计等价证明。

模型：gpt-4.1-mini-2025-04-14；50 个独立题目；主计划 300 次完整运行、150 条公共前缀、900 次分支续跑。

## 正确性与恢复检查

离线正确性门禁、2 题真实冒烟及 10 题真实恢复门禁均已通过。恢复起点的输入状态、seed及首次请求参数一致，后续步骤顺序一致；真实 API 输出仍有波动，未声称恢复了不可访问的远端随机状态。

| checkpoint | 正常/恢复准确题数（各10题） | 首次请求相同 | 首次原始响应相同 |
|---|---:|---:|---:|
| after_plan | 7 / 5 | 10/10 | 5/10 |
| after_retrieval1 | 7 / 6 | 10/10 | 6/10 |
| after_read | 5 / 5 | 10/10 | 10/10 |

这些10题描述性差异既不证明恢复有害，也不证明分布等价；原始请求与回答已保留。

## 主试跑效果与成本

区间来自10000次共同按题聚类 bootstrap，保留每题全部方法、前缀、分支和失败记录，包含参考估计的不确定性。以下区间为点式95%区间。

| 方法 | A 准确率 | B 准确率 | ATE及95%区间 | 执行失败率 | 估算USD |
|---|---:|---:|---|---:|---:|
| full | 36.67% | 32.00% | -4.67 pp [-12.00, 2.67] | 0.0 | 0.343104 |
| after_plan | 36.67% | 32.00% | -4.67 pp [-12.00, 2.67] | 0.0 | 0.317293 |
| after_retrieval1 | 36.00% | 32.67% | -3.33 pp [-10.00, 2.67] | 0.0 | 0.285957 |
| after_read | 33.33% | 30.00% | -3.33 pp [-12.00, 5.33] | 0.0 | 0.217452 |

完整参考为全部安排任务上的失败计错 ITT；snapshot 是到达相应边界的条件效果。只有前置到达/完整面板可比时才报告差值。

| checkpoint | Snapshot ATE − Full ATE及95%区间 | ±2 pp精度目标 |
|---|---|---|
| after_plan | 0.00 pp [-6.00, 6.67] | insufficient evidence at ±2 percentage point target |
| after_retrieval1 | 1.33 pp [-4.67, 8.00] | insufficient evidence at ±2 percentage point target |
| after_read | 1.33 pp [-3.33, 7.33] | insufficient evidence at ±2 percentage point target |

不能用差异不显著宣称等价。即便某区间落入目标带，也只是本次pilot的描述性精度；零/低方差尤其不能当作正式等价认证。

## 完整成本核算

全部阶段API尝试：2856；已知/保守预留费用合计 **$1.189882**，低于授权的$20估算账本上限。费用是实际usage×公开费率估算，不是实际账单。

主完整参考费用：$0.343104；snapshot首次组合试验（公共前缀只计一次，含三个快照）：$0.786676；其中公共前缀：$0.073082。

组合首次试验与三个独立checkpoint方案不同。共享前缀按1/3分摊仅用于可加的成本归因；单checkpoint方案截断到该边界的实测调用组件、保留该边界一次保存和全部A/B续跑。USD来自实测组件；独立方案耗时是组件重构推算，不是另跑三次的实测。

| checkpoint | 相对完整参考的组件费用变化 | 独立方案模型调用 | 后加一个候选干预的续跑费用推算 |
|---|---:|---:|---:|
| after_plan | -7.52% | 750 | $0.170546 |
| after_retrieval1 | -16.66% | 750 | $0.145313 |
| after_read | -36.62% | 600 | $0.078673 |

新增候选推算保留原A，每条既有前缀新增一个处理分支，以本次B的续跑费用作代理；不同干预的token与缓存行为可能不同。input/output/cached token、模型/检索/保存/恢复时间、快照字节、重试和未知账单项详见analysis.json和raw/calls.jsonl。

## 正式研究的探索性规划

只用独立新题目数扩展精度，不能把重复运行当独立问题。下面的N基于当前联合bootstrap题间方差、目标区间半宽0.02的正态近似，不是等价检验的功效计算；更多样本不会消除系统差异或人群错配。单次分配不足以支持可靠预算–精度曲线。

| checkpoint | 探索性所需独立题目数 | 参考+独立snapshot方案预算推算 |
|---|---:|---:|
| after_plan | 516 | 6.815299104 |
| after_retrieval1 | 513 | 6.454167912 |
| after_read | 383 | 4.293862024 |

## 偏差、复现和限制

- 原预算文档将smoke模型调用数写成30；实际固定调度为36（6 plan、14 read、16 answer）。总计划因此为2856，执行组别、问题、模型和流程均未更改。保留原文、偏差记录及冻结源码，不用改写计划掩盖差异。
- 50题、一个模型快照、固定500段候选语料，不能推广为全Wikipedia或所有agent的结论。模型可能依赖参数知识，服务时间漂移和缓存也可能影响结果。
- 初始snapshot到达率、失败原因、失败敏感性界限、load失败与下游失败分别保存在analysis.json。
- 原始数据在raw/，精确执行源码在frozen-source.zip；source hash和逐文件hash在raw/manifest.json。分析可直接从JSONL独立重建，已核对一致。
- 图表在analysis/effect_differences.png、analysis/costs.png、analysis/budget_precision.png。正式样本量与预算推算不构成自动启动下一次试验的授权。

## 完成后的核对

15项完整性审计全部通过，包括50题配额、实际最终检索k、首轮检索k、前缀未执行干预后步骤、原始评分重算、单一模型版本、缓存token不重复计价、费用分摊守恒、凭据未进入导出和JSONL独立重建一致。最终软件检查：Ruff、mypy通过，58项测试通过；新增回归测试直接执行冒烟工作流核对36次调用。预算计数更正在所有真实执行结束后完成，精确执行源码保留在frozen-source.zip。

所有主计划checkpoint均为150/150前缀到达、300/300完整参考到达。0次恢复加载失败、0次执行失败、0次API重试、0个未知费用项。全阶段实际usage：输入3,160,984 token（其中缓存826,624，不能再加一次）、输出108,422 token。记录的模型耗时合计约2,878秒，不含服务外环境准备；费用不含未取得账单的云主机费用。

重建数值分析：`uv run causal-eval pilot --output artifacts/rebuilt analyze --raw-dir artifacts/pilot-real/raw`。重建中文报告和审计：`uv run python scripts/finalize_real_pilot.py --run-dir artifacts/pilot-real`。无API key也可重建；此时仅跳过需要与当前密钥比较的泄露检查，不发起任何API请求。

## 图表

![效果差值及95%区间](figures/real-effect_differences.png)

![各独立方案组件成本](figures/real-costs.png)

![预算精度分析限制](figures/real-budget_precision.png)

## 事后缓存价格敏感性（非预设主要分析）

单checkpoint费用是组合试验中实测调用组件的重构，不是独立重跑方案的实际账单。不同checkpoint/方法间可能共享provider缓存，因此不能把7.5%/16.7%/36.6%的降幅全部归因于snapshot机制。

统一按无缓存输入价格重算，完整参考为$0.375514，三个checkpoint为$0.359456、$0.359147、$0.302930，对应降幅约4.28%、4.36%、19.33%。这是事后价格归一化推算，不是新增实测账单或预先规定的确认性分析；原账本和主要ATE/区间未改动。未来成本比较应独立测量或控制缓存与方法执行顺序。

该附录可用 `uv run python scripts/cache_sensitivity.py --run-dir artifacts/pilot-real` 从保存usage重建，结果见cache-sensitivity.json。
