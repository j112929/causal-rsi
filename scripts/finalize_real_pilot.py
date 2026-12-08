import argparse
import json
import os
from collections import Counter
from pathlib import Path

from causal_eval.pilot.analysis import analyze
from causal_eval.pilot.config import CHECKPOINTS
from causal_eval.pilot.data import score
from causal_eval.pilot.ledger import RecordedLedger

parser = argparse.ArgumentParser(
    description="Rebuild real-pilot report and integrity audit from saved records"
)
parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[1])
parser.add_argument("--run-dir", type=Path, default=Path("artifacts/pilot-real"))
args = parser.parse_args()
root = args.project.resolve()
out = args.run_dir if args.run_dir.is_absolute() else root / args.run_dir
l = RecordedLedger(out / "raw")
jobs = l.jobs("main")
calls = l.calls()
events = l.events()
assert len(jobs) == 1350 and all(
    j["status"] in {"complete", "failed", "blocked", "interrupted"} for j in jobs
)
report = analyze(l, out / "analysis")
questions = json.loads((root / "data/pilot-v1/questions.json").read_text())
gold = {q["id"]: q["answer"] for q in questions}
checks = {}
checks["reference_jobs_300"] = sum(j["method"] == "full" for j in jobs) == 300
checks["prefix_jobs_150"] = sum(j["method"] == "prefix" for j in jobs) == 150
checks["branch_jobs_900"] = sum(j["method"] in CHECKPOINTS for j in jobs) == 900
checks["all_50_question_ids"] = {j["task_id"] for j in jobs} == set(gold)
checks["reference_balanced_by_question"] = all(
    Counter(j["arm"] for j in jobs if j["task_id"] == q and j["method"] == "full")
    == {"A": 3, "B": 3}
    for q in gold
)
by_id = {j["run_id"]: j for j in l.jobs()}
retrievals = [e for e in events if e["kind"] == "retrieval" and by_id[e["job"]]["stage"] == "main"]
checks["first_retrieval_k_3"] = all(
    e["top_k"] == 3 for e in retrievals if e["step"] == "retrieval1"
)
checks["final_retrieval_treatment_correct"] = all(
    e["top_k"] == {"A": 3, "B": 8}[by_id[e["job"]]["arm"]]
    for e in retrievals
    if e["step"] == "retrieval_final"
)
checks["prefix_never_executes_final_retrieval"] = not any(
    by_id[e["job"]]["method"] == "prefix" and e["step"] == "retrieval_final" for e in retrievals
)
checks["scores_recompute"] = all(
    score(j["grading"]["raw_answer"], gold[j["task_id"]]) == j["grading"]
    for j in jobs
    if j.get("grading")
)
checks["one_model_snapshot"] = all(
    c.get("response_model") == l.manifest["protocol"]["model"]
    for c in calls
    if c["status"] == "complete"
)
checks["cached_tokens_subset"] = all(
    0 <= c["usage"]["cached_tokens"] <= c["usage"]["input_tokens"] for c in calls if c.get("usage")
)
key = os.environ.get("OPENAI_API_KEY", "")
checks["credential_not_in_exports"] = (
    all(key not in p.read_text() for p in (out / "raw").glob("*.json*")) if key else None
)
cost = report["costs"]
checkpoints = cost["by_checkpoint"]
checks["prefix_allocation_conserves_cost"] = (
    abs(
        sum(c["first_campaign_allocated_usd"] for c in checkpoints.values())
        - cost["snapshot_first_campaign"]["usd"]
    )
    < 1e-10
)
checks["estimated_budget_within_20"] = cost["all_stages_total"]["usd"] <= 20
second = analyze(RecordedLedger(out / "raw"), out / "rebuilt-analysis")
checks["raw_reanalysis_exact"] = report == second
(out / "final-audit.json").write_text(json.dumps(checks, indent=2))
assert all(value is not False for value in checks.values()), checks


def interval(e, key="ate"):
    if key not in e:
        return "不可用：" + str(e.get("unavailable", "未完成"))
    return f"{100 * e[key]:.2f} pp [{100 * e['ci95'][0]:.2f}, {100 * e['ci95'][1]:.2f}]"


methods = report["effects"]["methods"]
diffs = report["effects"]["differences"]
recovery = report["restoration"]["by_checkpoint"]
lines = [
    "# 真实 agent 试跑报告 — pilot v1",
    "",
    "本报告使用真实模型结果，未用 fixture 答案填充。它是可行性与精度试跑，不是统计等价证明。",
    "",
    f"模型：{l.manifest['protocol']['model']}；50 个独立题目；主计划 300 次完整运行、150 条公共前缀、900 次分支续跑。",
    "",
    "## 正确性与恢复检查",
    "",
    "离线正确性门禁、2 题真实冒烟及 10 题真实恢复门禁均已通过。恢复起点的输入状态、seed及首次请求参数一致，后续步骤顺序一致；真实 API 输出仍有波动，未声称恢复了不可访问的远端随机状态。",
    "",
    "| checkpoint | 正常/恢复准确题数（各10题） | 首次请求相同 | 首次原始响应相同 |",
    "|---|---:|---:|---:|",
]
request_audit = json.loads((out / "recovery-request-audit.json").read_text())
for cp in CHECKPOINTS:
    r = recovery[cp]
    a = request_audit[cp]
    lines.append(
        f"| {cp} | {r['normal']['correct']} / {r['restored']['correct']} | {a['same_request']}/10 | {a['same_raw_response']}/10 |"
    )
lines += [
    "",
    "这些10题描述性差异既不证明恢复有害，也不证明分布等价；原始请求与回答已保留。",
    "",
    "## 主试跑效果与成本",
    "",
    "区间来自10000次共同按题聚类 bootstrap，保留每题全部方法、前缀、分支和失败记录，包含参考估计的不确定性。以下区间为点式95%区间。",
    "",
    "| 方法 | A 准确率 | B 准确率 | ATE及95%区间 | 执行失败率 | 估算USD |",
    "|---|---:|---:|---|---:|---:|",
]
for m in ["full", *CHECKPOINTS]:
    e = methods[m]
    c = cost["full"]["usd"] if m == "full" else checkpoints[m]["standalone_measured_component_usd"]
    a = f"{e['a_correct']:.2%}" if "a_correct" in e else "不可用"
    b = f"{e['b_correct']:.2%}" if "b_correct" in e else "不可用"
    lines.append(
        f"| {m} | {a} | {b} | {interval(e)} | {e.get('failure_rate', '不可用')} | {c:.6f} |"
    )
lines += [
    "",
    "完整参考为全部安排任务上的失败计错 ITT；snapshot 是到达相应边界的条件效果。只有前置到达/完整面板可比时才报告差值。",
    "",
    "| checkpoint | Snapshot ATE − Full ATE及95%区间 | ±2 pp精度目标 |",
    "|---|---|---|",
]
for cp in CHECKPOINTS:
    d = diffs[cp]
    lines.append(
        f"| {cp} | {interval(d, 'difference')} | {d.get('precision_status', '人群不可比，未计算')} |"
    )
lines += [
    "",
    "不能用差异不显著宣称等价。即便某区间落入目标带，也只是本次pilot的描述性精度；零/低方差尤其不能当作正式等价认证。",
    "",
    "## 完整成本核算",
    "",
    f"全部阶段API尝试：{len(calls)}；已知/保守预留费用合计 **${cost['all_stages_total']['usd']:.6f}**，低于授权的$20估算账本上限。费用是实际usage×公开费率估算，不是实际账单。",
    "",
    f"主完整参考费用：${cost['full']['usd']:.6f}；snapshot首次组合试验（公共前缀只计一次，含三个快照）：${cost['snapshot_first_campaign']['usd']:.6f}；其中公共前缀：${cost['common_prefix_once']['usd']:.6f}。",
    "",
    "组合首次试验与三个独立checkpoint方案不同。共享前缀按1/3分摊仅用于可加的成本归因；单checkpoint方案截断到该边界的实测调用组件、保留该边界一次保存和全部A/B续跑。USD来自实测组件；独立方案耗时是组件重构推算，不是另跑三次的实测。",
    "",
    "| checkpoint | 相对完整参考的组件费用变化 | 独立方案模型调用 | 后加一个候选干预的续跑费用推算 |",
    "|---|---:|---:|---:|",
]
for cp in CHECKPOINTS:
    c = checkpoints[cp]
    change = (c["standalone_measured_component_usd"] / cost["full"]["usd"] - 1) * 100
    lines.append(
        f"| {cp} | {change:+.2f}% | {c['standalone_model_calls']} | ${c['additional_candidate_projection_usd']:.6f} |"
    )
lines += [
    "",
    "新增候选推算保留原A，每条既有前缀新增一个处理分支，以本次B的续跑费用作代理；不同干预的token与缓存行为可能不同。input/output/cached token、模型/检索/保存/恢复时间、快照字节、重试和未知账单项详见analysis.json和raw/calls.jsonl。",
    "",
    "## 正式研究的探索性规划",
    "",
    "只用独立新题目数扩展精度，不能把重复运行当独立问题。下面的N基于当前联合bootstrap题间方差、目标区间半宽0.02的正态近似，不是等价检验的功效计算；更多样本不会消除系统差异或人群错配。单次分配不足以支持可靠预算–精度曲线。",
    "",
    "| checkpoint | 探索性所需独立题目数 | 参考+独立snapshot方案预算推算 |",
    "|---|---:|---:|",
]
for cp in CHECKPOINTS:
    d = diffs[cp]
    lines.append(
        f"| {cp} | {d.get('formal_sample_size_projection', '不可用')} | {d.get('formal_budget_projection_usd', '不可用')} |"
    )
lines += [
    "",
    "## 偏差、复现和限制",
    "",
    "- 原预算文档将smoke模型调用数写成30；实际固定调度为36（6 plan、14 read、16 answer）。总计划因此为2856，执行组别、问题、模型和流程均未更改。保留原文、偏差记录及冻结源码，不用改写计划掩盖差异。",
    "- 50题、一个模型快照、固定500段候选语料，不能推广为全Wikipedia或所有agent的结论。模型可能依赖参数知识，服务时间漂移和缓存也可能影响结果。",
    "- 初始snapshot到达率、失败原因、失败敏感性界限、load失败与下游失败分别保存在analysis.json。",
    "- 原始数据在raw/，精确执行源码在frozen-source.zip；source hash和逐文件hash在raw/manifest.json。分析可直接从JSONL独立重建，已核对一致。",
    "- 图表在analysis/effect_differences.png、analysis/costs.png、analysis/budget_precision.png。正式样本量与预算推算不构成自动启动下一次试验的授权。",
    "",
]
(out / "real-report.md").write_text("\n".join(lines))
(root / "docs/pilot/real-report.md").write_text("\n".join(lines))
(root / "docs/pilot/real-summary.json").write_text(
    json.dumps(
        {
            "status": report["status"],
            "effects": report["effects"],
            "costs": {k: v for k, v in cost.items() if k != "per_job"},
            "checkpoint_reach": report["checkpoint_reach"],
            "audit": checks,
        },
        indent=2,
    )
)
print(
    json.dumps(
        {
            "methods": methods,
            "differences": diffs,
            "total_estimated_usd": cost["all_stages_total"]["usd"],
            "audit": checks,
        },
        indent=2,
    )
)
