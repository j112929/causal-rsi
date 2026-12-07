import json
from typing import Any

from causal_eval.core.schemas import ExperimentResult
from causal_eval.estimation.ate import estimate_ate
from causal_eval.estimation.diagnostics import holm_adjust


def estimate_result(result: ExperimentResult, bootstrap_samples: int = 2000) -> dict[str, Any]:
    estimates = []
    records = [r for r in result.records if r.get("status") == "complete"]
    failures = [r for r in result.records if r.get("status") == "failed"]
    for metric in result.manifest["metrics"]:
        control = sorted([r for r in records if r["arm"] == "control"], key=lambda r: r["unit"])
        treatment = sorted([r for r in records if r["arm"] == "treatment"], key=lambda r: r["unit"])
        if result.design == "paired":
            common = {r["unit"] for r in control} & {r["unit"] for r in treatment}
            control = [r for r in control if r["unit"] in common]
            treatment = [r for r in treatment if r["unit"] in common]
        try:
            estimate = estimate_ate(
                [r["outcome"]["metrics"][metric] for r in control],
                [r["outcome"]["metrics"][metric] for r in treatment],
                metric=metric,
                design=result.design,
                clusters=[r["task_id"] for r in control],
                treatment_clusters=[r["task_id"] for r in treatment],
                bootstrap_samples=bootstrap_samples,
                seed=result.manifest["seed"],
            )
            data = estimate.model_dump()
            data["role"] = (
                "confirmatory"
                if metric in result.manifest["confirmatory_metrics"]
                else "exploratory"
            )
            estimates.append(data)
        except ValueError as exc:
            estimates.append({"metric": metric, "unavailable": str(exc)})
    confirmed = [e for e in estimates if e.get("role") == "confirmatory"]
    adjusted = holm_adjust([e["diagnostics"]["p_value_approx"] for e in confirmed])
    for confirmed_estimate, p in zip(confirmed, adjusted):
        confirmed_estimate["diagnostics"]["holm_p_value_approx"] = p
    return {
        "experiment_id": result.experiment_id,
        "design": result.design,
        "estimates": estimates,
        "manifest": result.manifest,
        "failures": len(failures),
        "limitations": result.limitations
        + (["Execution failures excluded; attrition can bias estimates"] if failures else [])
        + [
            "Average effects do not reveal individual counterfactual outcomes",
            "Intervals are pointwise; Holm correction uses approximate bootstrap-normal p-values",
        ],
    }


def markdown_report(report: dict) -> str:
    lines = [
        f"# Experiment {report['experiment_id']}",
        "",
        f"Design: {report['design']}",
        "",
        "| Metric | Effect | 95% CI | SE | n |",
        "|---|---:|---|---:|---:|",
    ]
    for e in report["estimates"]:
        if "unavailable" in e:
            lines.append(f"| {e['metric']} | unavailable: {e['unavailable']} | | | |")
        else:
            lines.append(
                f"| {e['metric']} | {e['effect']:.6f} | [{e['ci_lower']:.6f}, {e['ci_upper']:.6f}] | {e['standard_error']:.6f} | {e['sample_size']} |"
            )
    lines += ["", "## Limitations", ""] + [f"- {x}" for x in report["limitations"]]
    lines += [
        "",
        "## Reproducibility manifest",
        "",
        "```json",
        json.dumps(report["manifest"], indent=2),
        "```",
    ]
    return "\n".join(lines) + "\n"
