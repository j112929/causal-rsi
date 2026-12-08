"""Offline report reconstruction; never changes candidate/gates."""

import argparse
import json
import shutil
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("docs/calibration-v4"))
    args = parser.parse_args()
    s = json.loads((args.directory / "summary.json").read_text())
    args.output.mkdir(parents=True, exist_ok=True)
    results = s["results"]
    metrics = [m for c in results for m in c["metrics"].values() if m.get("applicable")]
    minimum_n = int(np.ceil(1 + 7 * 4 * np.log(80) / (3 * 0.02)))
    minhalf = float(7 * 4 * np.log(80) / (3 * 599))
    lines = [
        "# V4：零方差与校准精度验证",
        "",
        f"**覆盖率门禁：{s['coverage_gate']}。实际精度门禁：{s['precision_gate']}。生产资格：False。新增付费调用：0。**",
        "",
        f"完成19×5000＝95000次离线SCM模拟，含原17个场景及预设的两个600题精度场景。{sum(c['coverage_gate'] for c in results)}/19场景通过覆盖率门禁。适用指标共{len(metrics)}个。完整原始记录和oracle均保留；模拟结果不是新的真实agent答案。",
        "",
        "## 本轮解决了什么",
        "",
        "对有已知固定支持集、iid题目聚类、固定样本量的答案对比，使用现有empirical Bernstein有限样本界。零方差仍有正的区间宽度，不需要除以bootstrap标准误；因此避免了v3的稀疏studentization失败。这是已有定理的应用，不是新的统计定理，也不覆盖任意题目依赖或自适应采样。",
        "",
        "校准预先改为每场景5000次，并冻结新64位命名空间种子。对56个适用指标，真实覆盖率恰好95%时，覆盖率门禁的误阻断概率由union bound控制在约0.15%以内（仅覆盖率门禁的MC操作特性，不含bias/availability；不是结果覆盖率保证）。这项设计在新验证前确定，不用于推翻v2/v3失败。",
        "",
        "## 覆盖率与宽度必须分别阅读",
        "",
        "| 场景 | 指标 | 覆盖率 [MC95%区间] | 可用数 | 平均宽度 | 半宽≤.02比例 |",
        "|---|---|---|---:|---:|---:|",
    ]
    for c in results:
        for name, m in c["metrics"].items():
            if m.get("applicable"):
                lines.append(
                    f"| {c['scenario']['name']} | {name} | {m['coverage']:.4f} {m['coverage_mc_ci95']} | {m['available']}/{m['replicates']} | {m['mean_width']:.4f} | {m['precision_fraction']:.4f} |"
                )
    lines += [
        "",
        "## 精度与下一步限制",
        "",
        f"对于支持集[-2,2]的方法差值，600题时，即使观测方差为零，未截断半宽也至少为{minhalf:.5f}（约{100 * minhalf:.2f}个百分点）。仅使这个加性项降至2个百分点，就需要至少{minimum_n}个独立题目；存在非零方差时还需要更多。这是本区间构造的宽度下限，不是所有有效区间的样本量下界，不是自动追加样本授权。",
        "",
        "两个预设600题场景若未通过精度门禁，就不能称该保守基线满足原成本/精度目标。高覆盖或过度覆盖不是nominal95%的精确校准，也不是统计等价。固定600题研究尚未获得可用推断方案。",
        "",
        "费用总体支持没有证明，成本差/比区间未在本轮修复或验证；原独立成本实验与新题真实确认仍NOT RUN。不得将答案界套用到费用，也不假设预算账本就是实际账单的硬总体界。旧估计器、旧结果和生产门禁均未替换。",
        "",
        "下一阶段需要在预定适用条件下寻找更紧且在稀疏样本可用的推断方法，或明确接受保守区间的样本/预算代价。必须先固定方案再独立验证，不能在本轮结果上反复调参。",
        "",
        "## 重建",
        "",
        "```bash",
        "uv run python scripts/calibration_v4.py --tier validation --output artifacts/calibration-v4-validation",
        "uv run python scripts/calibration_v4_report.py --directory artifacts/calibration-v4-validation",
        "```",
        "",
        "参见冻结protocol.json / protocol.md、calibration-summary.json、环境environment.json。JSONL含种子、spec hash、总体及样本条件oracle、失败记录与每次区间。断点续跑和缓存校验不需要API。",
        "",
        "![效果差值覆盖率](coverage.png)",
        "",
        "![效果差值平均宽度](width.png)",
    ]
    (args.output / "report.md").write_text("\n".join(lines) + "\n")
    shutil.copy2(args.directory / "summary.json", args.output / "calibration-summary.json")
    selected = [c for c in results if c["metrics"]["effect_difference"].get("applicable")]
    positions = np.arange(len(selected))
    fig, ax = plt.subplots(figsize=(11, 5))
    for i, c in enumerate(selected):
        m = c["metrics"]["effect_difference"]
        lo, hi = m["coverage_mc_ci95"]
        ax.errorbar(
            i, m["coverage"], yerr=[[m["coverage"] - lo], [hi - m["coverage"]]], fmt="o", color="C0"
        )
    ax.axhline(0.95, color="black", ls="--")
    ax.set_ylim(0.93, 1.005)
    ax.set_ylabel("Population effect-difference coverage (MC CI)")
    ax.set_xticks(positions, [c["scenario"]["name"] for c in selected], rotation=65, ha="right")
    fig.tight_layout()
    fig.savefig(args.output / "coverage.png", dpi=160)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar(positions, [c["metrics"]["effect_difference"]["mean_width"] for c in selected])
    ax.axhline(0.04, color="black", ls="--", label="Full width .04 precision target")
    ax.set_xticks(positions, [c["scenario"]["name"] for c in selected], rotation=65, ha="right")
    ax.set_ylabel("Mean effect-difference interval width")
    ax.legend()
    fig.tight_layout()
    fig.savefig(args.output / "width.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
