"""Reconstruct method/cell costs from raw usage, with source-isolated outputs."""

import argparse
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--raw-dir", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    manifest = json.loads((a.raw_dir / "manifest.json").read_text())
    jobs = [json.loads(x) for x in (a.raw_dir / "runs.jsonl").read_text().splitlines()]
    calls = [json.loads(x) for x in (a.raw_dir / "calls.jsonl").read_text().splitlines()]
    source = {
        "manifest_sha256": sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest(),
        "origin": str(a.raw_dir.resolve()),
    }
    rid = sha256(json.dumps(source, sort_keys=True).encode()).hexdigest()
    out = (
        a.output
        / manifest["config"]["version"]
        / manifest["workflow"]
        / manifest["backend"]
        / manifest["phase"]
        / rid
    )
    out.mkdir(parents=True, exist_ok=True)
    guard = out / "source.json"
    if guard.exists() and json.loads(guard.read_text()) != source:
        raise ValueError("Different source in report destination")
    guard.write_text(json.dumps(source, indent=2))
    by_job = {j["run_id"]: j for j in jobs}
    groups = defaultdict(list)
    for c in calls:
        j = by_job[c["job"]]
        key = json.dumps([j["method"], j["cell"], j["cost_scope"]], sort_keys=True)
        groups[key].append(c)
    result = []
    for key, cs in groups.items():
        method, cell, scope = json.loads(key)
        tokens = {
            k: sum(
                (c.get("usage") or {}).get(k)
                for c in cs
                if isinstance((c.get("usage") or {}).get(k), (int, float))
            )
            for k in ["input_tokens", "output_tokens", "cached_tokens"]
        }
        unknown = sum(
            not c.get("usage")
            or any(
                not isinstance(c["usage"].get(k), (int, float))
                for k in ["input_tokens", "output_tokens", "cached_tokens"]
            )
            for c in cs
        )
        result.append(
            {
                "method": method,
                "cell": cell,
                "cost_scope": scope,
                "attempts": len(cs),
                "priced_or_reserved_usd": sum(c["charged_estimate_usd"] for c in cs),
                "tokens_known_sum": tokens,
                "unknown_usage_attempts": unknown,
                "hypothetical_no_cache_price_usd": None
                if unknown
                else (tokens["input_tokens"] * 0.4 + tokens["output_tokens"] * 1.6) / 1e6,
                "normalization_claim": "Hypothetical price normalization, NOT actual no-cache execution",
            }
        )
    complete = len(jobs) == len(manifest["schedule"]) and all(
        j["status"] in {"complete", "failed", "blocked"} for j in jobs
    )
    record = {
        "source": source,
        "backend": manifest["backend"],
        "complete_panel": complete,
        "status_counts": dict(Counter(j["status"] for j in jobs)),
        "scheduled_tasks": len(manifest["schedule"]),
        "observed_jobs": len(jobs),
        "unstarted_tasks": len(manifest["schedule"]) - len(jobs),
        "costs": result,
        "statistical_claim": "No same-precision efficiency conclusion; confirmation remains blocked and real full-run is not ground truth. Offline fixture usage has no real cost inference.",
    }
    (out / "costs.json").write_text(json.dumps(record, indent=2))
    print(out / "costs.json")


if __name__ == "__main__":
    main()
