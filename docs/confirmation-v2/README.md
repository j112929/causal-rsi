# Independent after_read validation v2

See [preflight report](preflight-report.md), [prospective protocol](../../protocols/confirmation-v2/protocol.md) and [audit](audit.md). **No new paid model calls were made. Statistical gates failed; confirmation and cost-interval stages are blocked.**

## Reproduce offline

```bash
uv sync --locked --extra pilot
uv run causal-eval confirmation prepare --source-parquet /path/to/hotpot-validation.parquet
# Omitting --source-parquet downloads the pinned public file, never calls a model.
uv run causal-eval confirmation --output artifacts/new-offline validate
uv run causal-eval confirmation --output artifacts/new-calibration calibrate --tier debug
uv run causal-eval confirmation --output artifacts/new-calibration calibrate --tier validation
uv run causal-eval confirmation --output artifacts/new-calibration budget
```

Use a fresh output directory if code/config changes. Full calibration is17 fixed cells ×2000 independent simulations,499 joint bootstrap draws each, with distinct debug/validation seeds. Raw per-replicate JSONL stores generation seed, source/spec hash, population and sample-conditional oracles, estimates, intervals and failure guards. Exact SCM/source+seed regenerates the question-level sufficient statistics. Interrupted calibration resumes completed rows; an incomplete final line is truncated, corrupt interior records are rejected.

No effects/thresholds/scenarios/seeds were changed after viewing validation. Cached complete cells can be reread to regenerate summary/report without rerunning their simulations. Preserve the locked environment; environment.json and uv.lock record exact dependency versions. Cross-environment bitwise consistency is not assumed.

SE and analytic-oracle diagnostics are explicitly post-hoc, do not alter the gate, and can be rebuilt:

```bash
uv run python scripts/confirmation_calibration_diagnostics.py --directory artifacts/new-calibration/calibration-validation
uv run python scripts/confirmation_analytic_checks.py --directory artifacts/new-calibration/calibration-validation
```

## Actual independent scheme schedule

Per question:6 full runs randomized3A/3B;3 independent prefixes each saved ONCE at after_read;6 A/B suffixes. Total30 model calls/question with no retries. A/B changes only last retrieval k3/8. Methods have balanced randomized first-block order within each phase; each question is run under both schemes. No local downstream-response cache crosses jobs or methods.

Cache request key is scoped by study/phase/method and recorded in the request hash/ledger. It is NOT a cache-disabling guarantee. The selected Chat Completions/model combination was not probed with a paid request. Unsupported API parameters must fail smoke, never be silently dropped. Actual cached tokens and hypothetical no-cache price normalization are reported separately.

## Future paid commands — NOT RUN

Previous pilot budget authority is not accepted. Obtain a new explicit approval first. Current failed statistical gate will reject cost/confirmation commands even if --approve-new-paid is supplied; do not edit proof files to bypass it. A revised estimator needs a versioned protocol and new independent validation, with old results retained.

After applicable gates pass and a new authorization exists:

```bash
uv run causal-eval confirmation --output artifacts/new-real run --phase smoke --backend real --approve-new-paid --validation artifacts/new-offline/validation.json --calibration artifacts/new-calibration/calibration-validation/summary.json
uv run causal-eval confirmation --output artifacts/new-real run --phase cost --backend real --approve-new-paid --validation artifacts/new-offline/validation.json --calibration artifacts/new-calibration/calibration-validation/summary.json
uv run causal-eval confirmation --output artifacts/new-real run --phase confirmation --backend real --approve-new-paid --validation artifacts/new-offline/validation.json --calibration artifacts/new-calibration/calibration-validation/summary.json
```

API key is read only from OPENAI_API_KEY. Budget reservations, retries, failed/blocked/interrupted jobs and raw answers persist. Same-manifest reruns skip completed jobs. Unknown paid attempts are not silently duplicated. Prefixes do not execute the final retrieval. Cache namespace is deterministically reconstructed by this runner from phase/method; bare agent restores are not a substitute for the full run context.

Analysis requires no API key/model call:

```bash
uv run causal-eval confirmation --output artifacts/rebuilt analyze --raw-dir /path/to/exported/raw --calibration artifacts/new-calibration/calibration-validation/summary.json
```

Real analysis uses physical full/snapshot job costs (all prefixes/save/restore included), not v1 three-checkpoint component decomposition. It reports paired question-cluster cost difference/ratio CIs and joint-bootstrap comparison, task reach/failures, availability and population guard. Downstream failures count incorrect; prefix loss withholds method differences. Primary inference must match validation source/protocol and pass its gate. Fixture/incomplete/unqualified results are marked explicitly. The goal is precision, not equivalence testing; no adaptive sample extension is allowed.

## Artifact map

- protocols/confirmation-v2/: immutable-old-asset hash inventory and prospectively fixed protocol/grid.
- data/confirmation-v2/: pinned selected IDs/gold, all-context corpus/index hashes, licence and separate setup metrics. Large .gz files can be rebuilt from the source.
- artifacts/confirmation-v2-final/calibration-validation/: all17 summaries,34000 per-replicate records, plots and diagnostics.
- artifacts/confirmation-v2-verified/: actual-large-corpus offline integration records and NOT-RUN real reports.
- docs/confirmation-v2/: reviewable report, gates, cost quote, environment and plots.

Tests forbid network sockets and use httpx.MockTransport for provider request/price/namespace checks. No mock answers are substituted for real model results.
