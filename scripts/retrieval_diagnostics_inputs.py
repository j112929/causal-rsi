"""Post-construction input audit only; no model calls or changes to execution plan."""

import argparse
import json
from collections import defaultdict
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("docs/retrieval-diagnostics-v1"))
    a = parser.parse_args()
    rows = [json.loads(x) for x in (a.plan / "cases.jsonl").read_text().splitlines()]
    groups = {}
    for condition in sorted({r["condition"] for r in rows}):
        subset = [r for r in rows if r["condition"] == condition]
        perq = defaultdict(list)
        for r in subset:
            perq[r["question_id"]].append(r)
        stats = {}
        for metric, fn in [
            ("all_final_sentences", lambda r: r["final_support"]["all_sentences"]),
            ("all_history_sentences", lambda r: r["history_support"]["all_sentences"]),
            ("sentence_recall", lambda r: r["final_support"]["sentence_recall"]),
            ("input_tokens", lambda r: r["input_token_estimate"]),
        ]:
            stats[metric] = sum(sum(fn(r) for r in rs) / len(rs) for rs in perq.values()) / len(
                perq
            )
        visible_before = 0
        lost = 0
        for r in subset:
            for before, after in zip(
                r["prepack_support"]["facts"], r["final_support"]["facts"], strict=True
            ):
                visible_before += int(before["sentence_visible"])
                lost += int(before["sentence_visible"] and not after["sentence_visible"])
        groups[condition] = {
            "independent_questions": len(perq),
            "branches": len(subset),
            **stats,
            "prepack_visible_fact_occurrences": visible_before,
            "fact_occurrences_lost_by_packing": lost,
            "packing_loss_fraction_among_visible": lost / visible_before
            if visible_before
            else None,
            "answer_accuracy": "NOT RUN",
        }
    a.output.mkdir(parents=True, exist_ok=True)
    (a.output / "input-diagnostics.json").write_text(
        json.dumps(
            {
                "scope": "Constructed input audit; not real answer outcomes or a causal estimate",
                "groups": groups,
            },
            indent=2,
        )
    )
    lines = [
        "# 已构造输入的支持句与打包检查",
        "",
        "下表来自待执行请求，未调用模型。它只能说明证据字段可见性和打包损失，不能预测真实准确率。每组50题、150分支，先在题内平均再跨题平均。Oracle的100%可见由构造保证，不是能力结果。",
        "",
        "| 条件 | 最终全部支持句可见 | 全历史全部支持句可见 | 最终支持句召回 | 平均本地输入token | 打包丢失事实次数/打包前可见次数 | 答案正确率 |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for condition, g in groups.items():
        lines.append(
            f"| {condition} | {g['all_final_sentences']:.2%} | {g['all_history_sentences']:.2%} | {g['sentence_recall']:.2%} | {g['input_tokens']:.1f} | {g['fact_occurrences_lost_by_packing']}/{g['prepack_visible_fact_occurrences']} | NOT RUN |"
        )
    lines += [
        "",
        "重排只用公开词汇评分，评估之后才读取支持标签。该事后输入审计不改变固定的重排规则、主要比较、计划顺序或请求；替换算法需要另一个版本。完整输出及分母见input-diagnostics.json。",
    ]
    (a.output / "input-packing-report.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(groups, ensure_ascii=False))


if __name__ == "__main__":
    main()
