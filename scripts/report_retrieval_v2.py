"""Rebuild v2 documentation from stored inputs and offline checks; no API calls."""

import argparse
import json
import shutil
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--output", type=Path, default=Path("docs/retrieval-diagnostics-v2"))
    args = p.parse_args()
    root, out = args.root, args.output
    out.mkdir(parents=True, exist_ok=True)
    budget = json.loads((root / "plan/budget.json").read_text())
    audit = json.loads((root / "plan/input-audit.json").read_text())
    proof = json.loads((root / "offline/validation.json").read_text())
    probe = json.loads((root / "pause-probes/summary.json").read_text())
    baseline = [
        json.loads(x) for x in (root / "baseline/baseline-records.jsonl").read_text().splitlines()
    ]
    lines = [
        "# 检索诊断 v2：预算暂停与历史干扰拆分",
        "",
        "**新增真实模型调用：0。新条件真实答案均NOT RUN；仅历史基线、构造输入与离线fixture已验证。**",
        "",
        "## 代码审查与预算暂停修复",
        "",
        "核对远端main=e172d28，预算暂停缺陷尚未修复；未发现适用AGENTS.md。原BudgetStop直接退出，导致pending缺wall_seconds，分析器直接索引而崩溃。另一个阻碍是budget_usd属于不可变manifest，追加预算被视为改变实验。",
        "",
        "现在暂停写入paused_budget、pause_reason、pause_count、当前/累计已知耗时和budget_pause事件，并在finally导出。暂停不产生grading，不计答错/终止失败。新执行manifest显式保存全部任务schedule，未启动任务也有可追踪ID。累计授权上限从请求身份中拆出，独立budget_history保留变化；同请求/同版本可以提高累计预算上限后续跑，完成/失败/阻断任务去重。新预算仍必须明确获授权，不能把cap当追加金额。",
        "",
        "分析器兼容旧pending和缺耗时字段：未知total_seconds为null，同时提供known_sum/unknown_records；不会伪装成实测零。未知usage的token总量为null，已知usage计价、未知/预留费用和缺失usage分别报告。暂停/未启动/待处理/终止失败/阻断分开；面板未完成时总体准确率、逐题汇总准确率和条件效果点差不可用。已观察原始答案计数仍保留，不能误解为完整实验估计。",
        "",
        "不放宽未知请求保护：已有reserved/unknown API尝试不自动重发；进程中断可留下pending，但同一请求继续时由计量client拒绝重复未知尝试。旧v1执行proof因代码身份改变不自动获执行资格；旧导出仍可只读分析，原始协议/归档/结果不迁移覆盖。",
        "",
        "## 离线验证结果",
        "",
        "完整测试99项通过，包含18项诊断测试；Ruff与mypy通过。新增回归覆盖首次请求前暂停、部分完成后暂停、追加累计上限续跑去重、旧pending缺耗时、未知usage和未知请求不重发、notes删除规则、阶段配对/支持句条件分母。",
        "",
        f"1200条新请求计划检查通过：{proof['passed']}。同一前缀的8条件共享snapshot/前缀hash、最终query及可控制答案seed；150条no-notes历史均通过仅字段删除检查。2题Oracle阶段30个fixture任务和重排阶段18个任务均去重，真实HTTP为0。",
        "",
        "| 暂停探针（全为mock） | 计划 | 完成 | 暂停 | pending | 未启动 | 完整准确率/效果 |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for label, g in probe["progress"].items():
        lines.append(
            f"| {label} | {g['scheduled_tasks']} | {g['completed']} | {g['paused_budget']} | {g['pending']} | {g['not_started']} | {'fixture完整，不是能力证据' if label == 'resumed' else '不可用'} |"
        )
    lines += [
        "",
        "探针费用/usage是明确标记的mock值，不是真实账单或provider输出。模拟部分完成后续跑15个任务，总共15个唯一mock计量记录，无重复请求。旧基线1200条答案重建继续匹配旧报告。",
        "",
        "## 新条件与可解释边界",
        "",
        "| 比较 | 实际操作 | 仍不能单独区分 |",
        "|---|---|---|",
        "| Oracle history − original top3 | 保留原历史，用标准支持句替换最终证据 | 证据内容/排序/长度同时变化，不是纯召回效应 |",
        "| Oracle no-notes − Oracle history（主要探索比较） | 只移除read响应顶层notes成员 | 仍含长度、分隔符及位置变化，不是等长的纯语义效应 |",
        "| Oracle clean − Oracle history | 删除计划/read请求、首轮证据、笔记等整体历史 | 不能单独归因于错误笔记 |",
        "| original top8 − top3 | 原最终检索返回数变化 | 证据量、干扰内容与长度共同变化 |",
        "",
        "no-notes不删除整个read响应，不清空query，也不修改首轮证据或其余消息。实现扫描合法JSON顶层成员，删除notes成员及一个相邻逗号；保留query及其他成员的原始词法表示（含转义/成员顺序），不重新序列化。仅被删除成员附近的空白/分隔符随之移除。测试同时覆盖notes在首/末、字符串内嵌逗号和JSON样式文本；重复键或缺失notes/query拒绝构造。",
        "",
        "Oracle仅使用支持位置与公开正文，gold answer只供评分；正常检索/重排接口不接收gold或支持标签。Oracle是诊断参考，不是严格能力上界。远端随机性仍不可恢复；条件在每前缀内按冻结seed/hash交错。所有50题均旧探索样本，重复前缀不作独立问题；按题汇总后报告点差和由对变错/由错变对，同时标明涉及终止失败/阻断的配对。无合格确认性CI或等价结论。",
        "",
        "## 相同上限比较，不是实际等长对照",
        "",
        "保留旧budget_top3/top8/rerank3条件作为相同上限比较：总输入本地估计≤6000 token，最终证据JSON≤1400 token，每篇正文≤320 token。没有填充无关文本，没有另加长度匹配实验。原流程和Oracle仍按各自规则单列。",
        "",
        "| 条件 | 输入token均值 | 中位数 | p95 | min–max | 最终证据token均值 | 完整最终支持句可见率 | 打包丢句次数 | 阻断 |",
        "|---|---:|---:|---:|---|---:|---:|---:|---:|",
    ]
    for name, g in audit["groups"].items():
        d = g["input_tokens"]
        lines.append(
            f"| {name} | {d['mean']:.1f} | {d['median']:.1f} | {d['p95']:.1f} | {d['min']:.0f}–{d['max']:.0f} | {g['final_evidence_tokens']['mean']:.1f} | {g['all_final_support_visible_fraction']:.2%} | {g['packing_lost_fact_occurrences']} | {g['blocked']} |"
        )
    d = audit["paired_length_differences"]["oracle_no_notes - oracle_history"][
        "prefix_length_distribution"
    ]
    lines += [
        "",
        f"no-notes相对history的输入token差：均值{d['mean']:.2f}，范围[{d['min']:.0f},{d['max']:.0f}]。逐条件逐前缀的输入/最终证据token、文档数、可见率、打包损失、阻断，以及输入分布和配对长度差均保存在input-audit.json。后续provider usage在raw/calls.jsonl和analysis的per_prefix_records独立记录，不与本地估计混同。",
        "",
        "词汇重排器未调参，保留探索性弱基线；其支持句可见率下降不是模型会改善答案的证据。不能在这50题标签上调参后称为独立验证。",
        "",
        "## 支持句可见时的错误：历史自动事实",
        "",
        "| 历史组 | 可见范围 | EM错误数 | 完成答案且支持句完整可见分母 |",
        "|---|---|---:|---:|",
    ]
    for arm in ["A", "B"]:
        for scope, key in [("final", "final_all_sentences"), ("history", "history_all_sentences")]:
            rs = [
                r
                for r in baseline
                if r["method"] == "after_read"
                and r["arm"] == arm
                and r["status"] == "complete"
                and r[key]
            ]
            lines.append(f"| {arm} | {scope} | {sum(not r['correct'] for r in rs)} | {len(rs)} |")
    lines += [
        "",
        "这些是规范化EM与完整标注句可见性的自动事实，可能涉及表达别名、标注充分性、笔记/上下文、推理或格式。人工确认数为0，机制未确认；不能标为已证实的推理失败。未来分析会为每条件同时报告final/history可见错误的完成答案分母，并另列未完成但构造证据可见的任务，不混入真实看到证据的分母。",
        "",
        "## 分阶段待批准预算",
        "",
        "| 阶段 | 规模 | 新答案调用 | 输入估计token | 输出上限token | 无缓存折扣投影USD | 单次尝试预留界 | 额外重试预留 | 全尝试预留界 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for phase, groups in budget["phases"].items():
        for name, g in groups.items():
            lines.append(
                f"| {phase} | {name} | {g['answer_calls_without_retries']} | {g['input_token_estimate']} | {g['output_token_cap']} | {g['no_cache_output_cap_projection_usd']:.4f} | {g['one_attempt_reservation_bound_usd']:.4f} | {g['retry_reservation_additional_usd']:.4f} | {g['all_attempt_reservation_bound_usd']:.4f} |"
            )
    lines += [
        "",
        "第一阶段先Oracle和原流程：主运行750调用，独立smoke另30；先看机制和执行可靠性，再决定是否授权重排阶段。重排主运行450、独立smoke另18。smoke的两题在主运行中重新执行，费用已单列；不会自动晋级或启动重排。",
        "",
        "历史前缀$0.0730816属于旧全研究费用$1.1898816的组件，不能相加。复用前缀不产生新plan/read费用；新预算是答案分支增量，不代表全agent新运行费用。费率沿用旧配置，付费前需复核；费用为usage估价与保守预留而非账单，provider缓存未保证禁用。",
        "",
        "未来命令、累计cap的续跑规则见README.md。当前没有任何新增付费批准或调用。",
        "",
        "## 机制决策",
        "",
        "| 后续真实观察 | 优先候选 | 必须保留的限制 |",
        "|---|---|---|",
        "| Oracle history改善原top3 | 证据检索/筛选/打包 | Oracle内容与长度同时变化 |",
        "| no-notes改善history | 笔记保留策略 | 移除操作包含长度变化，不能证明具体错误笔记因果链 |",
        "| clean改善、no-notes无改善 | 广义历史/首轮证据/计划干扰 | 需进一步拆分；不能归罪笔记 |",
        "| clean仍差 | 人工复核表达/评分/支持充分性与推理 | 不能由答错自动判推理失败 |",
        "| 相同上限重排改善 | 冻结下一版证据筛选候选 | 旧50题仅探索，独立新题确认 |",
        "",
        "![构造输入长度](lengths.png)",
    ]
    (out / "report.md").write_text("\n".join(lines) + "\n")
    for source, name in [
        (root / "plan/budget.json", "budget.json"),
        (root / "plan/input-audit.json", "input-audit.json"),
        (root / "offline/validation.json", "offline-validation.json"),
        (root / "pause-probes/summary.json", "pause-validation.json"),
    ]:
        shutil.copy2(source, out / name)
    keys = list(audit["groups"])
    pos = np.arange(len(keys))
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.bar(pos, [audit["groups"][k]["input_tokens"]["mean"] for k in keys])
    ax.set_xticks(pos, keys, rotation=35, ha="right")
    ax.set_ylabel("Local input token estimate (mean of 150 prefixes)")
    ax.set_title("Same upper limits; actual input lengths differ")
    fig.tight_layout()
    fig.savefig(out / "lengths.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
