# Phase 1 implementation checklist

## Audit (2026-12-07)

The selected workspace initially contained only platform directories, attachments, and empty library/scratch/shared folders. It had no Git checkout, project dependency files, AGENTS.md, or agent-replay-mvp source. No repository URL or credentials were supplied. This is a standalone implementation at `/workspace/causal-rsi`; no reuse claim is made. A future integration should map existing event IDs, checkpoint boundaries, evaluation metrics, and benchmark datasets before adding another instrumentation layer.

There were no trace schemas, replay engines, evaluation interfaces, or benchmarks to reuse locally. Architectural gaps were all five requested runtime capabilities and experimental orchestration.

Reviewed current [LangGraph persistence documentation](https://docs.langchain.com/oss/python/langgraph/persistence), then exercised installed stable LangGraph 1.2.25: StateGraph.compile(checkpointer=..., interrupt_before=...), get_state(), InMemorySaver.get_tuple()/put(), invoke(None, config). Portable restore uses actual checkpoint channels/versions, not just state values. No private LangGraph internals are imported. The dependency lock records compatible versions selected by uv on Python 3.12; CI also covers Python 3.11.

## Dependency-order checklist

- [x] Project packaging, strict Pydantic schemas and explicit adapter protocol.
- [x] SQLite trace metadata, structured dependencies, recursive sensitive-key redaction, OpenTelemetry spans, JSONL export.
- [x] Strict portable serialization, content-addressed snapshots, version/integrity checks, independent restore.
- [x] Recorded/live/intervention replay, isolated mock dependencies, conservative downstream recomputation.
- [x] Intervention registry, boundary and type validation, five operators, immutable branch copies and provenance.
- [x] Paired/independent ATE, subgroup CATE, task-cluster bootstrap, uncertainty, diagnostic warnings, approximate Holm correction.
- [x] Randomized assignment/order, seeds, parallel jobs, persisted manifests, failure accounting and resumption.
- [x] Mock benchmark environments, portable LangGraph checkpoint adapter and offline RAG graph.
- [x] Synthetic positive/negative/null SCM simulations, heterogeneity, mediation and observational confounding contrast.
- [x] CLI, JSON/Markdown reports, offline CI, unit/integration/statistical tests and demonstration.
- [x] Document research baselines, limitations and future controller contract.

## Validation strategy

Storage/intervention/replay unit checks precede full pipeline tests. Integration tests cover branch independence, exact deterministic metric replay (excluding wall clock latency), stochastic sampling, parallel persistence, no-op resumption and LangGraph restoration. Statistical checks use seeded simulations with predefined thresholds: absolute bias <0.025, RMSE <0.04, empirical coverage >=0.83 and null false-positive rate <=0.17 over 60 simulations. These broad finite-simulation tolerances detect gross errors; they do not certify nominal asymptotic coverage. Ruff, mypy and pytest run during integration and after final changes. CI runs without API keys.

## Deliberate limits

No pre-existing repository audit could be performed beyond the workspace inventory. DoWhy and real model providers are optional future integrations. No autonomous changes, model training, recursive execution or automatic promotion are present. Local isolation is enforced for supplied mock dependencies; arbitrary adapter code requires a separate process/container policy. Research hypotheses remain hypotheses.
