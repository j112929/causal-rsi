# 评分独立验证：准备状态与阻塞项

本目录是准备记录，不是 answer-confirmation-v1 的替代协议，也不是新冻结设计。

## 仓库核对

2026-12-08核对 origin/main 与本地均为 d485e95b67ade6d2d84d2f3e86f00616ae98a6ff，初始工作区干净，无适用 AGENTS.md。fetch 后远端仅 main 分支。搜索仓库、当前 /workspace 文件与可读 /tmp，没有找到 answer-confirmation-v1 或所述历史评分审计。现有 Oracle 原始结果仍在，但不能假定它们就是“796条/144组合”的审计总体。

因此未核实550/796、未生成144组合实际评审包、未选择新题、未重建 rubric、未更改冻结设计、未填写人工标签、未实现依赖未知协议的真实调度器。新增真实调用0。旧协议、标签、原始结果均未覆盖。已向用户请求冻结材料的提交/分支/路径。

## 已实现的通用离线工具

`scripts/review_answers.py` 支持 export、import、adjudication-queue、summary。输入是JSON数组，每项含 question_id、question、answer、references、布尔 em；references必须来自已核验的固定资料。附加字段不会进入公开包。

- 按精确“question_id—answer”去重，拒绝同组合内容/EM冲突。全部EM拒绝组合纳入；EM阳性按预先给定seed的SHA顺序取固定数量。SHA只用于复现抽样/排序，不证明iid。
- 明确校验拒绝组合数（真实历史材料应传144）；不会为达到144编造、丢弃或补充数据。阳性仅代表输入源中的有限抽样，不外推全部阳性。
- 两份公开包独立排序，仅含匿名item_id、问题、答案、固定参考及rubric；没有组别、配对、原审计、EM或假设。题目内容本身可能透露关联，无法保证评审者无法识别题目。
- private目录保存映射、来源摘要与原始导入判断，不能发给评审者。公开包本身也不应与仓库研究说明一起发送。应由未接触旧标签的协调者分发；不要由脚本联系任何人。
- 每名评审提供唯一reviewer_id、attestation=independent_human_review，judgments数组含item_id、label(correct/incorrect/unresolved)、reason、category。允许部分完成，空模板没有默认答案。
- 两名独立评审判断后，分歧进入第三名裁决队列。三人身份不得重复，原始导入不得覆盖。软件只能检查声明，不能证明真实人员独立或盲态。
- 一致率只用两名都提交的组合为分母；未导入时是null，不是0。保留分歧类型、未决与最终标签；输出question_id以便按题处理相关性，无iid区间。裁决不改写初始一致率。
- 工具同样可传输未来新答案的盲评，但必须先取得冻结源、rubric和实际完整运行身份，不能把fixture当新题队列。

命令模板（尚未具备真实source/rubric，不直接运行）：

```bash
uv run python scripts/review_answers.py --output artifacts/answer-review-history-v1 export \
  --source VERIFIED_SOURCE.json --rubric FROZEN_RUBRIC.txt \
  --seed PREDECLARED_SEED --positive-limit PREDECLARED_COUNT --expected-rejected 144
uv run python scripts/review_answers.py --output artifacts/answer-review-history-v1 import \
  --slot reviewer1 --responses HUMAN_ONE.json
uv run python scripts/review_answers.py --output artifacts/answer-review-history-v1 import \
  --slot reviewer2 --responses HUMAN_TWO.json
uv run python scripts/review_answers.py --output artifacts/answer-review-history-v1 adjudication-queue \
  --destination artifacts/answer-review-third-v1.json
uv run python scripts/review_answers.py --output artifacts/answer-review-history-v1 import \
  --slot adjudicator --responses HUMAN_THREE.json
uv run python scripts/review_answers.py --output artifacts/answer-review-history-v1 summary
```

## 材料到达后的执行资格清单

先核验v1协议、样本清单、rubric、模型/提示、实际语料/索引/manifest与hash，保存来源；审计与原始答案逐条映射，明确796与144的分母。不可用旧Oracle题集自动替代新题。

再核对一题一个新前缀、配对独立恢复、条件顺序、完整账本、未知请求不重发、预算暂停/去重、进度导出。只有实际v1中已有规则可直接补实现；规则变化应另建版本并保留v1。身份proof必须在最终执行源码完成后重建，不能借用旧研究proof。

执行前检查：全部开发/探索题排除；共享支持文档、页面来源、实体/主题形成的跨题关联；模型服务时间/顺序分块。数据固定不等于独立抽样。若实体重叠连成单一大簇，不能假装有足够独立簇推断。

预先定义固定样本描述与模型条件推断的目标。若正式检验指标改变效果，应另版写明 D=(semantic_B-semantic_A)-(EM_B-EM_A)，共同按题或预定义依赖簇保留四项的联合分析；规定主检验、多重性、未决上下界和评审误差敏感性。不得以两个p值一显著一不显著证明D不同。未经v1核验，不把上述候选方法当冻结统计方案。

未决标签分别按有利/不利于各对比的界报告，不默认删题；评审分歧按原始两人分别重算；服务时间漂移按预设时间块报告。样本量/可检测效果必须使用实际v1 N及配对不一致率的明确假设，不能承诺±2pp或引用旧383/600题估算。

## 预算与授权

本轮真实调用0、费用0。没有v1的模型、N、条件数、smoke题数、token上限和重试规则，无法给出可信的新smoke/主运行具体预算。旧Oracle $0.40/$0.10/$1.60费率不是已核验的新确认预算；不复用旧$4.30授权。材料齐全后再核验官方现价，分列smoke/主运行/重试预留/历史沉没成本，并保存累计cap语义。

最小下一步是提供缺失冻结材料并安排独立评审人员，当前无需付费授权。只有身份检查、人员就绪、具体阶段付费批准和执行smoke门禁全部满足，才启动真实主运行。smoke不依据准确率决定继续。
