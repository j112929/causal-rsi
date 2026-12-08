# Paper-study v2：实际QA检索资产的独立身份锁

本版本只改变身份/执行资格，不改变既有工作流、候选、题目、评分或统计主张。旧paper-study-v1配置/协议/数据/归档与结果不覆盖。新目录：artifacts/paper-study-v2-verified。旧proof失效，不迁移执行。

## 实际资产锁

configs/paper-study-v2/qa-assets.json独立于data/confirmation-v2/manifest.json，记录后者原始bytes SHA，以及语料gzip、索引gzip和loader问题文件的SHA。锁文件本身SHA也进入QA identity。先核对manifest与独立pin，再核对其files map及实际文件；语料/索引与manifest一起更新也不能满足原pin。

QA validation、执行、续跑均生成同一workflow identity；实际retriever由第二次校验后的同一组bytes解压构造，拒绝两次检查之间更换资产。既有LocalRetriever仍验证索引corpus_hash。运行manifest与proof.identities.qa记录检索身份，快照versions记录study digest和显式retrieval_assets；新资产不能恢复旧快照或原目录续跑。

若故意更新资产，必须发布新实验版本/资产pin并使用新目录。不能只把manifest改成自洽就称兼容，也不修改旧快照或旧proof以绕过拒绝。当前pin资产与旧实际文件一致，只补身份规则。

numeric identity不打开QA检索目录或pin。可单独validate --workflow numeric并得到仅numeric的proof；QA失败不会要求数学实验补齐QA资产。共同源码/依赖/新题manifest仍按既有规则锁定。

## 资格重建与边界

全新workflow-scoped-v2 proof只有identities中相应工作流完全匹配才能用于该真实运行；旧v1 identity结构也不接受。paper-study-v2配置继承v1矩阵/统计阻塞状态，不自动解锁confirmation。

Oracle条件不变，继续使用retrieval-diagnostics-v2与旧50题/原pilot500段语料/冻结after_read前缀；其Archive本来已检查原始归档和dataset hashes。本次只在新paper-study-v2目录重新生成Oracle输入与离线proof，不复用旧目录。no-notes删除规则、标签隔离和按题点估计限制均不变。

smoke阶段仅检查请求/模型身份、格式、恢复、计量、失败与重试保护。不根据准确率挑选是否继续。Oracle主实验750调用、两个workflow smoke及独立成本设计均需单独授权，不能自动晋级。模型页目前标Deprecated；批准smoke后若模型不可用则报告失败，不切换模型也不启动主实验。

## 实际运行状态与预算

本计划不是付费授权。新增真实调用0；Oracle和成本结果NOT RUN。当前官网模型页列出gpt-4.1-mini-2025-04-14，输入/缓存/输出费率$0.40/$0.10/$1.60每百万token；日期/来源/页面SHA见本轮price-check。账户可用性未调用API核验，预算为估价而非账单。

唯一待批准阶段是Oracle2题smoke：30答案调用，最多60个HTTP尝试；输入本地估计34879、输出上限3840 token（不含重试）。无缓存折扣输出上限投影$0.0200956，单次尝试预留界$0.084288、额外重试预留$0.084288、合计$0.168576。建议独立累计cap $0.20。该批准不包括750主运行或任何其他阶段。

cap是各目录包含历史已花/保留的累计上限，重启不清零；提高cap需另批。未知请求不自动重发。历史研究$1.1898816及其中prefix$0.0730816为旧沉没成本，不是新预算，不相加。费用明细、缓存usage、失败和预算暂停全部保留。

统计资格、最终N及确认方案仍阻塞。后续独立成本设计仅先报告实测调用/费用/耗时/失败，不能提前声称同精度优势或等价；有限样本full不是真值。没有新实证就不改写旧机制结论。
