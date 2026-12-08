# Retrieval diagnostics v1

本版本只完成实现、历史基线重建与离线验证。旧50题及已见结果用于探索，不能称预注册确认试验。新条件的真实答案尚未观察，以下比较与配置在新调用前固定。

## Provenance

使用pilot-v1的50题、500段本地语料、相同模型快照/温度/提示词/评分器。公开数据来源、CC-BY-SA-4.0许可、选择规则及问题ID在原data/pilot-v1/ATTRIBUTION.md和manifest.json中；本protocol.json重复固定ID并记录数据/语料/提示词/归档hash。

从原real-evidence.zip直接读取记录，逐一验证after_read快照内容hash、执行位置、pending步骤和local RNG，以及boundary state一致性。冻结源码与当前版本审查显示agent/config/data/tokenizer不变；当前model/ledger实现用于新增调用，代码/依赖hash锁定。旧CLI和预算helper变化不作为干预机制。原始归档不解压覆盖任何旧文件。

## Design

每题三条已保存公共前缀，每条执行七个新的答案分支：original_top3/original_top8、oracle_history/oracle_clean、budget_top3/budget_top8/budget_rerank3。总共1050次无重试答案调用，不重新生成计划/笔记。旧答案仅作为单列历史基线，不冒充新增对照答案。各前缀条件顺序按seed/hash固定随机排序；同前缀保持最终query和可控制answer seed，远端API仍可能随机。

主要探索性比较：budget_rerank3−budget_top3的按题平均EM差值；每题先保留三个前缀全部条件再汇总。Oracle清理历史和原流程top8−top3为次要探索性比较。成本/延迟/支持句可见/unknown/格式为辅助指标。没有通过统计门禁的确认性CI不输出，也不宣称等价。选机制后，另冻结方案并用排除旧50题的新样本确认。

正常检索先获取相同top8候选，top3取其前三，已逐条与历史top3/top8返回及原始回答请求核对。重排器只读取PublicQuestion、最终query与候选公开文本；评分为0.6query覆盖+0.3问题覆盖+0.1标题query覆盖−0.15最大已选Jaccard冗余，按id打破平分，贪心选3。它不读取答案、支持位置或标准证据，且不进行语义推理。Reranker接口可替换，换算法需要新版本。

## Oracle isolation

Oracle构造器仅接收支持标题/句索引和公开context正文，不接收gold answer。原历史条件保留原始消息及第一轮证据/模型笔记，用标准支持句替换最终检索证据；干净条件只保留原系统指令、原问题、标准支持句和相同答案格式指令。标准正文自然包含答案不等于额外注入gold字段。Oracle不是严格能力上界。正常路径不得访问支持标签，所有gold仅在评估字段供评分使用，不传给model.complete。

## Packing and measurement

固定预算比较使用相同打包器：总模型输入本地保守估计≤6000 token，最终证据完整JSON≤1400 token，单篇正文≤320 token，按id去重、保留排序、依次前缀截取。元数据也计入预算。不删改历史；无法容纳的历史会阻断，Oracle标准句不被静默截断。预算是相同上限而非相同实际输入长度。历史original请求不使用新packer，单独报告。

支持标题按独立标题召回；支持句按标注位置召回，并报告全部支持句可见率。以完整规范化句在实际证据字段中可见为规则，不将标题命中或模型转述当作充分证据。区分未检索、正文原有但截断/打包丢失、同标题正文变体。历史可见性包含首轮与最终证据。检查是否丢句不能证明剩余证据足以回答。

人工复核每类固定hash取最多6例，含原证据/笔记/query/评分。自动检测和待确认机制假设分开，允许多标签及无法确定；不得由最终错误直接推断推理错误。报告分母、涉及问题数和标签重叠。

## Execution boundary and costs

本阶段没有新增付费授权。API key仅从环境读取。真实命令同时要求新授权flag、新预算、匹配当前代码和请求plan hash的离线验证proof。借用旧$20授权无效。重试/超时/unknown尝试处理复用原计量client；终止失败保留，断点仅复用同job同请求，无法确认是否付费的尝试不自动重发。单写进程锁和manifest保护运行目录。

共享历史前缀费用$0.0730816为原试验沉没成本，不再收费，也不能从累计研究成本中抹去。新增预算仅对应答案分支，不能代表fresh full-agent成本。prepare中每前缀检索一次，其计时均分到五个非Oracle条件；恢复均分到七条件，重排计入对应条件。它们不是answer运行时的新工具调用。模型usage/cache/failure/retry费用按实际账本记录，公开费率估算并非账单，provider缓存未声称禁用。

可选2题真实smoke在独立目录进行，增加42次答案调用；其预算不能隐藏在1050次完整实验中。执行命令见docs/retrieval-diagnostics-v1/README.md。
