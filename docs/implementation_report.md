# Phase 1 implementation report

Completed standalone implementation on 2026-12-07. No existing Git checkout or agent-replay-mvp source was available. The package is in `/workspace/causal-rsi`.

## Delivered

Framework-independent schemas/protocols; SQLite tracing and OpenTelemetry event spans; JSONL export and recursive sensitive-key redaction; SHA-256 verified portable snapshots; explicit replay modes; typed, boundary-validated interventions and provenance; paired/independent task-cluster ATE and paired subgroup CATE; bootstrap uncertainty and diagnostics; randomized orchestration with parallel workers, failure persistence and resumption; read-only JSON evidence export; offline mock environments and real LangGraph checkpoint restoration; CLI and JSON/Markdown reports; uv lockfile and offline GitHub Actions configuration.

## Verification

- Ruff lint and formatting passed.
- mypy passed across 38 source files.
- pytest: **38 passed**, final run 36.31 seconds on Python 3.12.14.
- uv lock compatibility check passed (65 resolved packages).
- Source distribution and wheel built successfully.
- CLI integration tests execute trace, snapshot, live and recorded replay, experiment, JSON/Markdown report and resumption in separate processes.
- Additional tests cover concurrent trace edges, OpenTelemetry export, metadata namespaces, strict serialization, snapshot tampering and branch isolation, all intervention operators, DAG invalidation, changed mock tool arguments, side-effect gating, stochastic execution, failure retry, independent assignment, one-task uncertainty rejection, CATE and Monte Carlo behavior.
- GitHub Actions is configured for Python 3.11 and 3.12. It has not run remotely because no Git repository/remote was supplied. Python 3.11 was not locally executed.

## End-to-end demonstrations

[Synthetic experiment](../experiments/final-demo/29f857c5f374424790a2e4308a1ee6f4.md): 30 tasks × 5 paired repetitions, 300 executions, zero execution failures. Retrieval top-k 3 → 10 recovered quality ATE **0.21**, matching the known effect. Common random numbers cancel shared additive noise, producing a degenerate quality interval; success ATE was **0.32**, 95% interval **[0.1867, 0.4667]**. Token usage increased by **12** tokens. These mock token costs are simulated accounting units, not provider bills.

[LangGraph RAG experiment](../experiments/final-rag/d0fc04e4640d42e190007f6043da054e.md): 4 tasks × 3 paired repetitions, 24 executions, zero failures. Reversing the fixed ranking removed required evidence and reduced quality by **1.0**. Each run restored a checkpoint in a fresh graph/checkpointer.

Additional 24-task offline benchmark runs completed without execution failures: reliable-tool substitution improved task quality by **0.4028**, 95% interval **[0.2639, 0.5417]**; disabling relevant memory reduced quality by **1.0**; reversed retrieval reduced quality by **1.0**. Saved JSON reports are under `experiments/tool`, `experiments/memory`, and `experiments/retrieval`.

## Synthetic statistical evidence

Seed 42; 100 simulations per scenario, 60 independent task clusters and 3 repetitions per task; 500 cluster-bootstrap draws per simulation.

| Scenario | Truth | Bias | RMSE | Empirical coverage | Null false-positive rate |
|---|---:|---:|---:|---:|---:|
| positive | 0.21 | 0.000740 | 0.011920 | 93% | — |
| negative | -0.21 | -0.000709 | 0.011919 | 92% | — |
| zero | 0.00 | 0.001524 | 0.013154 | 91% | 9.00% |

The observed 91–93% coverage and 9% null rejection rate are finite-simulation measurements, not proof of nominal 95% calibration. Acceptance thresholds were declared in the implementation plan and statistical tests. The confounded null observational contrast was about -0.078 despite zero causal ATE. Confidence intervals and diagnostic warnings remain necessary.

## Measured research baselines

[Full research output](../experiments/final-research/benchmark-research.json) includes all five requested baselines. Values below use 20 tasks and 2 paired repetitions per task.

| Baseline | Estimated effect | Absolute error | Executed runs | Generated tokens | Wall seconds |
|---|---:|---:|---:|---:|---:|
| end_to_end_evaluation | unavailable | — | 20 | — | 0.4695 |
| full_run_ab | 0.210000 | 0.000000 | 80 | 1680.0 | 2.0550 |
| naive_trace_replay | 0.000000 | 0.210000 | 40 | 600.0 | 2.1400 |
| one_component_ablation | -0.060000 | 0.000000 | 80 | 880.0 | 2.2158 |
| snapshot_intervention | 0.210000 | 0.000000 | 80 | 1680.0 | 2.3472 |

The single-arm evaluator has no causal contrast. Ablation has a different target effect (-0.06) and must not be compared as the same estimand. Stale trace reuse is deliberately invalid: it reconstructs the control outcome and reports zero instead of 0.21. Full-run A/B and snapshot intervention recover the same correct effect. The known quality mechanism attribution selected retrieval; tool and memory had zero synthetic quality effect.

Recorder overhead comparison (20 alternating trials per mode): SQLite/OpenTelemetry mean **0.026786s** per run versus schema-only trace construction **0.000515s**; additional measured time **0.026271s**. The default OpenTelemetry provider has no exporter; configured exporters can change this cost. These small synthetic workloads amplify storage overhead and do not predict live-model overhead.

Power/sample-size sweeps at 20, 60 and 120 task clusters (30 simulations per setting) are included in the research JSON, reporting bias, RMSE, coverage and rejection rates under stochastic outcomes. Execution counts and generated-token accounting expose sample and cost requirements; no general sample-efficiency superiority is claimed.

H1 remains unconfirmed: the supplied mock has no expensive pre-boundary work, and full-run and snapshot experiments consume the same generated tokens. H2 is supported only in the intentionally stale synthetic comparator. H3 is supported only for the supplied known synthetic mechanism, not live agents.

## Limitations and unresolved integrations

- No pre-existing repository, Git commit, or agent-replay-mvp reuse audit was possible. Manifests record null Git commit plus a source hash, locked dependencies, dataset hashes, model identities and seeds.
- The included LangGraph graph and mocks are offline. Real providers and DoWhy are optional and not configured.
- Isolation is fresh in-memory state and controlled mock dependencies. Arbitrary adapter code is trusted; an OS/container sandbox is a separate deployment concern.
- Portable LangGraph snapshots support strict JSON state and quiescent static boundaries. Arbitrary subgraphs, dynamic interrupts, nonportable objects and pending writes are outside the contract.
- Runtime failures are reported separately and excluded from numerical effect estimates; differential attrition can bias results.
- One task cluster does not support task-population uncertainty. Exploratory/CATE multiplicity must be handled in the study design. Holm p-values use a bootstrap-normal approximation.
- Resumption retries uncommitted/failed jobs; external side-effect exactly-once semantics are not promised.
- No autonomous modification, training, recursive controller, or automatic promotion is implemented.
