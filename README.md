# Causal Agent Evaluation Runtime — Phase 1

A framework-agnostic Python runtime for tracing, verified snapshots, replay, controlled mechanism interventions, and clustered causal effect estimation. LangGraph is the first graph adapter. Everything runs offline; no API key is needed. No self-modification or recursive optimization is implemented.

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
