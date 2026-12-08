"""Post-hoc price normalization from saved usage; no provider requests."""

import argparse
import json
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--run-dir", type=Path, default=Path("artifacts/pilot-real"))
args = parser.parse_args()
r = json.loads((args.run_dir / "analysis/analysis.json").read_text())
p = r["manifest"]["protocol"]["prices_per_million"]
f = r["costs"]["full"]
base = (f["input_tokens"] * p["input"] + f["output_tokens"] * p["output"]) / 1e6
result = {
    "exploratory_posthoc": True,
    "not_actual_bill": True,
    "full_no_cache_normalized_usd": base,
    "note": "Counterfactual price normalization only; cross-checkpoint/provider-cache carryover can affect measured component fees. Not an independently executed standalone campaign.",
    "checkpoints": {},
}
for cp, v in r["costs"]["by_checkpoint"].items():
    value = (
        v["standalone_input_tokens"] * p["input"] + v["standalone_output_tokens"] * p["output"]
    ) / 1e6
    result["checkpoints"][cp] = {
        "no_cache_normalized_usd": value,
        "relative_change": value / base - 1,
    }
(args.run_dir / "cache-sensitivity.json").write_text(json.dumps(result, indent=2))
