# Real-agent pilot v1 evidence

See [the report](../../docs/pilot/real-report.md) for results, assumptions, cost accounting and limitations.

`real-evidence.zip` contains the real provider records, snapshots, trace database and JSONL export, manifests, gate checks, audit, figures, and the exact frozen execution source. It includes the original planning arithmetic error with a documented post-run correction; execution and primary analysis were not changed.

Extract at the repository root and reconstruct the analysis without API calls:

```bash
mkdir -p artifacts
unzip experiments/pilot-v1/real-evidence.zip -d artifacts
uv sync --locked --extra pilot
uv run causal-eval pilot --output artifacts/rebuilt analyze --raw-dir artifacts/pilot-real/raw
```

The archive uses public HotpotQA/Wikipedia-derived text under CC-BY-SA-4.0; attribution and pinned dataset provenance are in `data/pilot-v1/ATTRIBUTION.md` and the run manifest. It contains no API key. Provider usage-priced costs are estimates, not invoices. All effect-difference intervals exceed the ±2pp planning target; this pilot does not prove equivalence.
