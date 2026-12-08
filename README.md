# Causal Agent Evaluation Runtime — Phase 1

A framework-agnostic Python runtime for tracing, verified snapshots, replay, controlled mechanism interventions, and clustered causal effect estimation. LangGraph is the first graph adapter. Core demos run offline; no API key is needed. The separately gated real-agent pilot requires explicit paid approval. No self-modification or recursive optimization is implemented.

## Run

Requires Python 3.11+ and uv.

```bash
uv sync --locked
uv run causal-eval experiment --config configs/retrieval_experiment.yaml
uv run causal-eval trace --config configs/rag.yaml
uv run causal-eval snapshot --run-id RUN_ID
uv run causal-eval replay --snapshot-id SNAPSHOT_ID
uv run causal-eval report --experiment-id EXP_ID --format markdown
uv run causal-eval benchmark --suite synthetic --simulations 100
uv run causal-eval benchmark --suite tool
uv run causal-eval benchmark --suite memory
```

IDs and report paths are printed by the CLI. Artifacts default to `.causal-eval/`; put `--data-dir DIRECTORY` before the subcommand to change it. Recorded replay requires `--mode recorded --recorded-run-id RUN_ID`. Resume a saved experiment with `experiment --config CONFIG --resume-id EXP_ID` and the same manifest/configuration.

## Python example

```python
from causal_eval import CausalEvaluationRuntime
from causal_eval.adapters.mock import MockAdapter
from causal_eval.trace.store import TraceStore
from causal_eval.snapshot.store import SnapshotStore

runtime = CausalEvaluationRuntime(
    adapter=MockAdapter(),
    trace_store=TraceStore(".causal-eval/metadata.sqlite"),
    snapshot_store=SnapshotStore(".causal-eval/snapshots"),
)
snapshots = [runtime.capture(
    task={"id": str(i), "difficulty": i / 30},
    checkpoint="before_retrieval",
) for i in range(30)]
result = runtime.experiment(
    snapshot=snapshots,
    control={"retrieval.top_k": 3},
    treatment={"retrieval.top_k": 10},
    repetitions=5,
    metrics=["task_quality", "task_success", "token_usage"],
    design="paired", seed=42, workers=4,
)
report = runtime.estimate_effects(result)
print(report["estimates"][0])
```

The single-snapshot API also works. With one task cluster, population uncertainty is unavailable; use several independently sampled tasks for task-population conclusions. Deterministic mock replay reproduces task metrics exactly for the same seed; latency measures real elapsed time and varies.

Use `offline_rag_adapter()` from `causal_eval.adapters.langgraph` for a portable LangGraph RAG experiment. `configs/rag.yaml` demonstrates it. `LangGraphAdapter` accepts a user graph factory; see its docstring and [architecture](docs/architecture.md) for checkpoint and isolation requirements.

## Development

```bash
uv run ruff format --check src tests
uv run ruff check src tests
uv run mypy src
uv run pytest -q
```

[Implementation checklist](docs/implementation_plan.md), [architecture and causal assumptions](docs/architecture.md), [progress](docs/progress.md), and [implementation report](docs/implementation_report.md) describe the audit, evidence and limits. Optional real model benchmarks require a separately supplied adapter and explicit side-effect policy. Stored snapshots retain exact supported state; only trace sensitive fields are redacted.

Research baseline comparison (end-to-end evaluation, full-run A/B, deliberately stale trace reuse, component ablation and snapshot intervention):

```bash
uv run causal-eval benchmark --suite research
```

This reports measured errors, execution counts, generated tokens and wall time. The stale comparator is intentionally invalid. The mock has no expensive prefix, so this comparison does not establish snapshot cost savings.

## Reproducible real-agent pilot

The [pilot v1 guide](docs/pilot/README.md) implements a fixed 50-question HotpotQA experiment with one versioned real model, three intervention boundaries, restoration checks, full-run references, complete cost ledgers and joint question-cluster bootstrap analysis. [Prospective protocol](protocols/pilot-v1.md). Real calls are **not run** until explicitly authorized.

```bash
uv sync --locked --extra pilot
uv run causal-eval pilot --output artifacts/pilot-offline validate
uv run causal-eval pilot --output artifacts/pilot-budget budget
```

Real pilot completed: [results and limitations](docs/pilot/real-report.md). All 2856 actual model calls succeeded; total usage-priced estimate $1.189882. Checkpoint effect-difference intervals exceed the ±2 percentage point planning target, so this pilot does not establish statistical equivalence. Historical preflight budgets are retained with an explicit smoke-call-count erratum. Exact execution code is archived with the run artifacts; the current budget helper fixes the reporting arithmetic.

## Independent late-checkpoint validation

[Confirmation v2](docs/confirmation-v2/README.md) locks after_read, excludes the original50 IDs, independently executes full/snapshot schemes and interleaves method order. [Preflight results](docs/confirmation-v2/preflight-report.md):34000 known-oracle validation simulations completed;14/17 cells passed,3 failed the prespecified gates. New paid runs are **NOT RUN** and confirmation/cost inference is blocked. No reliable coverage or equivalence claim is made.

Offline interval-method revision: [calibration-v3](docs/calibration-v3/README.md) freezes and independently assesses a bootstrap-t candidate without changing the v2 execution estimator. Its 34,000 simulations did not pass the fixed gate; it is not enabled for real experiments.

The [v4 bounded-outcome baseline](docs/calibration-v4/README.md) completed 95,000 offline simulations: coverage/availability passed, but the separately frozen 600-question precision gate failed. It remains offline only; costs are not qualified by this bound.

[Retrieval diagnostics v1](docs/retrieval-diagnostics-v1/README.md) reconstructs the real pilot's evidence/answer gap and implements Oracle-history and fixed-budget reranking comparisons. New diagnostic answers are NOT RUN; offline validation and a separate paid budget are provided.

[Retrieval diagnostics v2](docs/retrieval-diagnostics-v2/README.md) fixes resumable budget pauses and legacy incomplete-run analysis, adds an isolated no-notes Oracle condition, and stages Oracle/control calls before optional same-upper-limit reranking. New paid model calls remain NOT RUN.

[Systems-paper study v1](docs/paper-study-v1/README.md) isolates analysis outputs by version/backend/phase/source, adds a safe arithmetic-tool workflow and an actually usable ordinary-prefix baseline, and provides held-out candidate lists, staged budgets and a [paper draft](paper/manuscript.md). New real results and final statistical qualification remain pending; no RSI or equivalence claim is made.

[Asset-locked execution v2](docs/paper-study-v2/README.md) independently pins the actual QA retrieval manifest/corpus/index and scopes proofs per workflow; numeric runs do not require QA assets. Fresh qualification and budgets are available, with all new real calls still NOT RUN. Only the next Oracle smoke $0.20 is awaiting explicit approval.
