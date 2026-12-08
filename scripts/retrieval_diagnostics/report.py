import json
import shutil
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def report(root, out):
    root = Path(root)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    baseline = json.loads((root / "baseline/baseline.json").read_text())
    budget = json.loads((root / "plan/budget.json").read_text())
    validation = json.loads((root / "offline/validation.json").read_text())
    lines = [
        "# 检索召回与答案准确率：探索性诊断 v1",
        "",
        "**真实 pilot 基线已重建；Oracle/固定预算/重排的新真实模型调用未运行，新增付费调用0。不能据此确定唯一错误机制。**",
        "",
        "## 已核对的事实",
        "",
        "原始归档中的1200条主试验答案逐条重评分，与冻结结果一致。50个独立问题、每组每题3次；不将150个分支当独立题目。原流程每篇文档最多320 token，无总证据打包上限；不能将历史top3/top8解释为固定输入预算对照。",
        "",
        "| 方法 | 组 | 正确率 | unknown | 格式错误 | 最终支持标题召回 | 最终支持句召回 | 最终全部支持句可见 | 历史全部支持句可见 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, g in baseline["groups"].items():
        m = g["question_macro"]
        method, arm = name.split("/")
        lines.append(
            f"| {method} | {arm} | {m['correct']:.2%} | {m['unknown']:.2%} | {m['format_error']:.2%} | {m['final_document_recall']:.2%} | {m['final_sentence_recall']:.2%} | {m['final_all_sentences']:.2%} | {m['history_all_sentences']:.2%} |"
        )
    transitions = baseline["after_read_transitions"]
    lines += [
        "",
        f"共享after_read前缀的150对分支：由对变错{transitions['correct_to_wrong']}，由错变对{transitions['wrong_to_correct']}，均对{transitions['both_correct']}，均错{transitions['both_wrong']}。逐题变化保存在per-question-changes.json；同题三个前缀仍属于同一个问题聚类。",
        "",
        "支持标题召回按独立标题计；支持句召回按标注句位置计，两者分母不同。句可见采用NFKC/空白/大小写规范化后的完整句在实际证据字段内匹配；历史指首轮与最终证据，不把模型笔记中的转述自动当作原句可见。它既不判断语义推理充分性，也不证明模型实际使用了证据。截断/打包丢失需原正文含该句、但传入字段不含；同标题不同正文单独标注。",
        "",
        "## 自动错误标注（可重叠）",
        "",
        "| 组 | 标签 | 分支数/分母 | 占比 | 涉及问题数 |",
        "|---|---|---|---:|---:|",
    ]
    for arm in ["A", "B"]:
        g = baseline["groups"]["after_read/" + arm]
        for label, m in sorted(g["labels"].items()):
            lines.append(
                f"| {arm} | {label} | {m['count']}/{m['branch_denominator']} | {m['fraction']:.2%} | {m['questions']} |"
            )
    lines += [
        "",
        "标签及两两重叠见baseline.json。normalized_em_mismatch只表示标准化exact-match失败，可能涉及表达、别名、推理等；不能直接认定推理失败。人工复核包按固定hash选择每类最多6例，含原问题、答案、gold评分依据、首轮/最终证据、笔记、最终查询。桥接实体、查询错误、错误笔记、推理错误均是待人工确认的假设，目前确认数为0，允许多标签和无法确定。",
        "",
        "## 新实验设计与未运行项",
        "",
        "固定模型gpt-4.1-mini-2025-04-14、temperature0、输出JSON格式和原评分器。复用150个经过内容hash验证的after_read快照及最终查询；原始top3/top8请求和局部seed逐条与历史一致。七条件在各前缀内按固定seed/hash排序执行，分支独立，不共享答案。远端API随机性及provider缓存不可恢复或保证禁用。",
        "",
        "| 条件 | 新真实答案 | 用途 |",
        "|---|---|---|",
        "| original_top3 / original_top8 | NOT RUN | 新时间段重新执行的原流程对照；历史答案另外报告 |",
        "| oracle_history | NOT RUN | 标准支持句替换最终证据、保留原历史 |",
        "| oracle_clean | NOT RUN | 只保留系统、原问题、标准支持句 |",
        "| budget_top3 / budget_top8 | NOT RUN | 同一确定性打包器下的固定上限比较 |",
        "| budget_rerank3 | NOT RUN | top8候选重排选3后使用同一打包器 |",
        "",
        "Oracle构造仅接收支持位置和公开正文，不接收gold answer；正文自然包含答案不属于额外注入gold。Oracle是诊断参考，不是严格能力上界。正常检索和重排仅接收公开问题、query和候选正文，无支持标签。",
        "",
        "固定预算为整个模型输入的本地保守估计≤6000 token、最终证据JSON≤1400 token、每篇正文≤320 token；不是强制每条请求消耗相同token。文档按id去重、依次前缀截取，元数据算入预算；原历史不删改，超过输入限制则记录阻断。原流程不套用新打包器，Oracle支持句不静默截断，超限记录失败。",
        "",
        "首版重排为无付费模型的贪心词汇覆盖：0.6×最终query词覆盖+0.3×问题词覆盖+0.1×标题query词覆盖−0.15×已选文档最大Jaccard重叠，id打破平分。仅看top8的已截取文本；不能识别语义同义、隐含桥接或句子推理关系，可通过Reranker接口替换。",
        "",
        "主要比较预设为budget_rerank3−budget_top3的答案EM；Oracle clean−history、原流程top8−top3、支持句可见率/费用/延迟为探索性比较。所有50题属于已见的探索样本；选机制后必须另冻结协议并在排除旧50题的新题上确认。当前统计门禁不支持这些新比较的确认性区间，因此仅报告按题均值、成对点差和分母，无确认性CI/等价。",
        "",
        "## 离线检查与预算",
        "",
        f"实际离线验证通过：{validation['passed']}。完整1050条计划通过共享前缀/seed/query、干净历史、预算及Oracle句可见性检查；2题42个fixture答案任务完成并重复运行去重，HTTP调用为0。fixture不是Oracle能力或重排准确率证据。",
        "",
        "| 条件 | 新调用数 | 本地输入token估计 | 输出token上限 | 无缓存折扣费用投影USD |",
        "|---|---:|---:|---:|---:|",
    ]
    for condition, m in budget["groups"].items():
        lines.append(
            f"| {condition} | {m['calls_without_retries']} | {m['local_input_tokens_estimate']} | {m['output_tokens_cap']} | {m['no_cache_usage_projection_usd']:.4f} |"
        )
    lines += [
        "",
        f"完整运行1050次答案调用，输入估计{budget['local_input_tokens_estimate']} token，输出上限{budget['output_token_cap_no_retry']} token。无缓存折扣、按输出上限的费用投影约${budget['no_cache_usage_projection_usd']:.4f}；所有请求都达到输入预留上限并用满两次尝试时，账本预留界约${budget['all_attempt_reservation_bound_usd']:.4f}。另做2题真实smoke会增加42次调用；完整+smoke投影约${budget['full_plus_optional_smoke']['no_cache_usage_projection_usd']:.4f}、全部尝试预留界${budget['full_plus_optional_smoke']['all_attempt_reservation_bound_usd']:.4f}。均未获本阶段付费批准。",
        "",
        f"串行模型时间按旧答案调用均值投影约{budget['latency_seconds_projection'] / 60:.1f}分钟，服务延迟/缓存行为会改变实际值。费用基于旧pilot配置费率，待真实运行前复核，不是账单。缓存token、失败和重试成本由账本记录；前缀旧费用$0.0730816是历史沉没成本，新预算只有增量答案调用，不能用来宣称新完整agent成本下降。",
        "",
        "本地检索在prepare时按前缀执行一次，计时均分到5个非Oracle条件；恢复计时均分到7个条件，重排计时仅归到rerank条件。它们是预构造输入的本地开销，不是答案运行时再次执行的工具调用或provider延迟。准备总耗时单独记录；实际调用usage为权威计费依据。",
        "",
        "## 下一步干预决策表",
        "",
        "| 观察到的独立诊断结果 | 优先候选 | 仍需排除的解释 |",
        "|---|---|---|",
        "| Oracle干净证据仍差 | 推理/答案表达/任务指令 | 评分别名、题目歧义、支持标注不充分；不能仅按答错判推理错误 |",
        "| Oracle清理历史明显有效 | 笔记与上下文管理 | 输入长度、位置变化和新API采样也会变化 |",
        "| 固定预算重排有效 | 证据筛选/排序 | 不能将多项同时变化归因于单一评分项 |",
        "| 支持句在检索或打包后经常不可见 | 检索、段落截取与打包 | 标题同名正文变体、标注位置及可见性检测误差 |",
        "| 新条件仍无清晰差异 | 保留无法确定，先人工复核 | 不不断追加旧题分支直到显著 |",
        "",
        "目前事实支持“证据可见性提高没有转化为本次pilot的EM提升”；尚无新Oracle/重排真实输出，无法在上述机制间作最终选择。",
        "",
        "![历史晚期checkpoint对照](baseline.png)",
    ]
    (out / "report.md").write_text("\n".join(lines) + "\n")
    for name in [
        "baseline.json",
        "source-audit.json",
        "transitions.json",
        "per-question-changes.json",
        "human-review.json",
    ]:
        shutil.copy2(root / "baseline" / name, out / name)
    shutil.copy2(root / "plan/budget.json", out / "budget.json")
    shutil.copy2(root / "offline/validation.json", out / "offline-validation.json")
    a = baseline["groups"]["after_read/A"]["question_macro"]
    b = baseline["groups"]["after_read/B"]["question_macro"]
    keys = ["final_document_recall", "final_all_sentences", "history_all_sentences", "correct"]
    pos = np.arange(4)
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(pos - 0.18, [a[k] for k in keys], width=0.36, label="Historical top3")
    ax.bar(pos + 0.18, [b[k] for k in keys], width=0.36, label="Historical top8")
    ax.set_xticks(
        pos,
        [
            "Final title recall",
            "All final support\nsentences visible",
            "All history support\nsentences visible",
            "Answer EM",
        ],
    )
    ax.set_ylim(0, 1)
    ax.set_ylabel("Equal-question mean (50 questions)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "baseline.png", dpi=160)
    plt.close(fig)
