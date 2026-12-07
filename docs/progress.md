# Progress

Phase 1 standalone runtime and offline demonstrations are complete. All five core modules, the mock runtime, LangGraph checkpoint adapter, orchestrator, CLI, offline benchmarks and CI configuration are implemented.

Final checks: Ruff lint/format, mypy (38 files), pytest (38 tests), dependency lock validation and wheel/source build passed locally. GitHub Actions is configured but has not run remotely.

Measured results, artifact links, open integrations and causal limitations are recorded in [implementation_report.md](implementation_report.md). No existing repository or agent-replay-mvp source was supplied. Real model providers, DoWhy, OS/container isolation and arbitrary subgraph checkpoints remain optional/outside the supported MVP contract. Research hypotheses are not assumed true; empirical coverage was 91–93% over 100 seeded simulations.
