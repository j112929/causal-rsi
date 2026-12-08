# Calibration v3

Independent offline assessment of a question-cluster bootstrap-t candidate. See [frozen protocol](../../protocols/calibration-v3/protocol.md).

Real model calls: **0**. Candidate is **not enabled for production**, even if empirical gates pass. V2 evidence remains unchanged.

Final validation results and paired diagnostics are recorded alongside the report after execution.

Completed: **7/17 cells passed; overall gate failed**. [中文结论](summary-zh.md) · [full report](report.md). All 34,000 new validation seeds are unique and disjoint from v2 validation. Bootstrap studentization failures were retained, not silently dropped. Software suite: 76 passed.

After the validation command, rebuild paired diagnostics and report without any API:

```bash
uv run python scripts/calibration_v3_compare.py --directory artifacts/calibration-v3-validation
uv run python scripts/calibration_v3_report.py --directory artifacts/calibration-v3-validation
uv run python scripts/calibration_gate_operating.py
```
