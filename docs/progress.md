# Progress

Phase 1 standalone runtime and offline demonstrations are complete. All five core modules, the mock runtime, LangGraph checkpoint adapter, orchestrator, CLI, offline benchmarks and CI configuration are implemented.

Final checks: Ruff lint/format, mypy (38 files), pytest (38 tests), dependency lock validation and wheel/source build passed locally. GitHub Actions is configured but has not run remotely.

Measured results, artifact links, open integrations and causal limitations are recorded in [implementation_report.md](implementation_report.md). No existing repository or agent-replay-mvp source was supplied. Real model providers, DoWhy, OS/container isolation and arbitrary subgraph checkpoints remain optional/outside the supported MVP contract. Research hypotheses are not assumed true; empirical coverage was 91–93% over 100 seeded simulations.

## Real-agent pilot

Completed the authorized real 50-question pilot: 300 full runs, 150 prefixes, 900 continuations; smoke/recovery/main gates passed. Usage-priced estimate $1.189882, no failed API attempts. Joint question-cluster confidence intervals do not meet the ±2pp target. See pilot/real-report.md. Frozen execution source and raw records are preserved separately from the post-run budget-arithmetic correction.

## Independent validation v2

Implemented independent after_read schemes,642 held-out-from-pilot IDs with disjoint2/40/600 cohorts,66635-paragraph fixed corpus, new paid-authorization gates, physical cost accounting and joint question analysis. Software checks:71 tests, Ruff and mypy pass. Independent validation17×2000 simulations completed;3 cells failed declared gates. No new paid model calls. See confirmation-v2/preflight-report.md; cost/confirmation reports remain NOT RUN.

Calibration v3: preserved v2 assets/source and froze a separate bootstrap-t candidate before debug/validation. Completed 17×2,000 new-seed offline simulations (7/17 cells passed); sparse bootstrap studentization also produced explicitly unavailable intervals. The candidate remains offline only. Full software suite: 76 passed. No new paid calls or real confirmation runs.

Calibration v4: froze a two-sided empirical Bernstein answer-contrast baseline with explicit iid/bounded/fixed-n assumptions and a preplanned 5,000 simulations/cell MC design. Completed 19 cells / 95,000 replicates; coverage gates passed for all cells and all applicable intervals available. The two n600 precision settings had mean effect-difference half-width .12449/.11703, so the independent .02 precision gate failed. No production replacement or cost qualification. 81 tests passed; no new paid calls.

Retrieval diagnostics v1: reconstructed 1200 historical main answers and matched archived accuracy; after_read had 13 correct→wrong versus 8 wrong→correct pairs while complete final support-sentence visibility rose44%→66%. Implemented seven isolated answer conditions on150 frozen prefixes, gold-isolated Oracle and label-free reranker, bounded deterministic packing, metered resumable answer runner and offline-only report. New real conditions NOT RUN; budget1050 calls (optional smoke+42) requires new authorization.

Retrieval diagnostics v2: confirmed main=e172d28 still had BudgetStop/pending wall-time failure. Persisted resumable paused_budget and measured cumulative timing, separated cumulative authorization cap from request identity, added explicit schedules and legacy unknown-time/usage analysis; incomplete accuracy/contrasts withheld. Added surgical read-notes member removal, eight-condition independent v2 plan and staged budgets. 99 tests passed, 1200 plans and48 fixture jobs validated, mock pause/resume probes passed; no new real calls. Old baseline1200 answers and prior evidence preserved.

Systems-paper study v1: fixed cross-phase analysis overwrite with source guards/migration, retained pause/resume/legacy tests, and introduced model-backed safe arithmetic tools plus independent full/ordinary/framework scheduling. Predeclared checkpoint×candidate×prefix grid and direct incremental-candidate runs; fixed new candidate cohorts excluding692 QA IDs. 106 workspace/clean-environment tests and both workflow fixture integrations passed. Oracle inputs refreshed without real calls. Confirmation N/method/main intervention remain pending exploration and statistical qualification; all prior failed calibrations preserved. Paper draft, references and license audit added; project license still owner decision.

Paper-study v2: latest58aef55 lacked actual retrieval binding. Added independent exact-byte QA pin, workflow-specific identities/proofs and retriever construction from verified buffers; old proof/snapshot/resume rejected on drift, numeric assets independent.114 tests passed (8 new regressions); baseline1200 answers, Oracle inputs/no-notes, pause/resume and QA/math fixture smokes revalidated in fresh directory. Official snapshot page now marksDeprecated; listed .40/.10/1.60 per-million prices verified without API calls. New real calls0; onlyOracle smoke30 calls/$0.20 requested, no automatic later stage.

User-authorized Oracle smoke only ($0.20 cap): completed30 real answer requests, allHTTP200/model snapshot/strictJSON/usage valid,0 retries/failures/unknown usage; usage-priced$0.011962 (not invoice),31777 input/396 output/4608 cached tokens. Real rerun dedup added0 calls. Main and other stages NOT STARTED;2-question output not used for accuracy-based continuation.


## Oracle主实验实际更新

750次真实答案调用已完成，usage估价$0.332056；旧50题探索性结果：top3 34.67%、top8 30.67%、Oracle history 44.67%、no-notes 42.00%、clean 55.33%。见[Oracle主实验报告](/workspace/causal-rsi/docs/paper-study-v2/oracle-main/report.md)。此更新取代前文主实验NOT RUN的当前状态，原准备材料保留为历史记录。没有新增成本效率、统计等价或机制确认主张；其他付费阶段未启动。
