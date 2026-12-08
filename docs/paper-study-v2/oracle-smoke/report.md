# Oracle smoke：获授权后的真实执行结果

**本次真实答案调用30，HTTP尝试30；未启动主实验、rerank或QA/math成本研究。**

授权来源：用户对“只执行Oracle smoke，30答案调用/最多60 HTTP尝试/累计cap$0.20”的明确“是”，annotation4683669b-61a5-4718-a30b-9e250385052a。审批不扩展到任何主运行，未动用旧$20授权。

## 执行可靠性验收

- 30/30 HTTP200，response_model全部为gpt-4.1-mini-2025-04-14；文档虽标Deprecated，本账户本次调用可用，不代表未来持续可用。
- 每个实际messages/seed/request hash与冻结plan逐条一致；2题×3前缀×5条件完整，strict JSON格式30/30，finish_reason均stop。
- 失败0、重试0、阻断/暂停0、未知usage0；实际usage和响应request_id齐全，request_id无重复。
- 再执行相同smoke命令仅验证去重：新增HTTP0，原30记录与费用不变。
- 恢复依据为此前内容hash/状态校验通过的历史after_read快照，真实请求匹配恢复后构造输入。本轮只运行答案，不重新生成上游前缀，不声称恢复了远端随机状态，也没有新增完整agent成本对照。
- 验收依据为执行/身份/格式/计量；下方答案正确率不用于选择条件或决定是否继续。

## 实际usage及估价

输入31777 token（含缓存4608），输出396 token。按实际provider usage×固定公开价估算 **$0.011962**，不是账单；低于批准cap$0.20。没有未知预留。剩余额度$0.188038仍仅属于smoke，不自动转为主实验预算。

Provider请求耗时合计27.87秒；不是整个CLI墙钟耗时。前缀生成是旧研究沉没成本，本次只有增量答案费用。缓存usage实记，不能把本次金额当作snapshot相对full的费用优势。

## 真实输出记录（仅2题，不作机制推断）

| 条件 | 正确/答案数 | unknown | 严格格式错误 | 完整最终支持句可见率 | usage估价USD |
|---|---:|---:|---:|---:|---:|
| original_top3 | 3/6 | 0 | 0 | 83.33% | 0.0028120 |
| original_top8 | 2/6 | 0 | 0 | 100.00% | 0.0042208 |
| oracle_history | 3/6 | 0 | 0 | 100.00% | 0.0021664 |
| oracle_no_notes | 3/6 | 0 | 0 | 100.00% | 0.0021100 |
| oracle_clean | 3/6 | 0 | 0 | 100.00% | 0.0006528 |

按题平均的点差如下；独立问题数是2，不是30或6，不计算确认性区间/等价。

| 比较 | 题均值差（百分点） | 由对变错 | 由错变对 | 配对前缀数 |
|---|---:|---:|---:|---:|
| oracle_history - original_top3 | 0.00 | 0 | 0 | 6 |
| oracle_no_notes - oracle_history | 0.00 | 0 | 0 | 6 |
| oracle_clean - oracle_history | 0.00 | 0 | 0 | 6 |
| original_top8 - original_top3 | -16.67 | 1 | 0 | 6 |

这些少量结果既不能证明Oracle无益，也不能定位笔记/推理瓶颈。no-notes移除仍含长度变化，clean改变多类历史，Oracle非严格能力上界；支持句可见但错仍可能是评分表达、支持标注、历史/上下文或推理问题，人工机制确认数为0。逐题/逐前缀、支持句可见错误条件分母、原答案和评分依据见analysis.json及raw。

## 证据状态与下一阶段

新增真实证据仅为API可用性和本次固定请求的执行可靠性，以及这2题的原始观察。主实验50题结果仍NOT RUN；同精度效率、统计资格/最终N和等价仍未解决。没有自动晋级。

若另获批准，下一阶段才是Oracle主实验750答案调用：投影$0.53275、全部尝试预留界$4.2144，建议独立累计cap$4.30。主运行包含这两题重做，费用另计；本次smoke批准不覆盖它。

## 无API重建

```bash
uv run python scripts/diagnose_retrieval_v2.py --output artifacts/oracle-smoke-approved-v2 analyze \
  --raw-dir artifacts/oracle-smoke-approved-v2/real-oracle/raw
```

分析按version/backend/phase/source隔离，CLI打印analysis_path。证据包包含approval、冻结plan/proof、原始calls/runs/events、分析及请求审计；不含凭据。
