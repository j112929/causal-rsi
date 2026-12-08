# Pilot v1 audit (before implementation)

Baseline: cb3d420. Reviewed README, schemas, trace recorder/store, snapshot manager/store/serializer, replay engine, confidence/ATE estimators, experiment runner/report, LangGraph adapter, CLI and integration tests.

Reusable: strict JSON state and verified content-addressed snapshots; explicit trace dependency edges; downstream recomputation; per-task cluster resampling primitives; offline CI.

Gaps:
1. Existing example has one retrieval boundary and no genuine model calls. Capture runs a new prefix for each requested checkpoint. Need a fixed sequential state machine that collects all three boundaries on one prefix, with full messages, evidence, cursor, pending steps and local RNG state.
2. Need normal-continuation/restoration checks from identical prefixes, repeated restore, corruption/failure and branch isolation tests. Remote model RNG is inaccessible; no byte-level determinism promise.
3. Trace has no real usage/pricing ledger. Need every API attempt, retry/timeout/unknown-billing accounting, input/output/cached token counts, save/restore costs and a persistent pre-call budget reservation.
4. Existing runner drops failed records on resume and old report excludes failures. Pilot must retain terminal failures and blocked descendants, use failure-as-incorrect ITT and separately label conditional populations.
5. Existing single-contrast bootstrap does not jointly resample all methods and reference uncertainty. Need one task-level draw for the complete method/prefix/branch panel, complete-population comparison gates and failure bounds.
6. Missing dataset/IDs/license, frozen corpus/index/ranker, exact prompts/model/scorer, prospective protocol, stage gates, deduplication, raw records, costs and plots.

Minimal extension: new isolated `causal_eval.pilot` package and `causal-eval pilot` CLI namespace, reuse existing SnapshotStore/AgentSnapshot and TraceRecorder. Fixed explicit workflow rather than extending generic LangGraph checkpoint support to unsupported graph shapes. The original LangGraph adapter and legacy behavior remain unchanged. Pilot snapshots describe this fixed workflow, not arbitrary external agent state.
