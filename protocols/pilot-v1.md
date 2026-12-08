> 后续状态：真实试跑现已完成，见 [真实结果报告](../docs/pilot/real-report.md)。本文件中的“未运行”及原始预算数字属于调用前的历史记录；smoke 30→36、总数2850→2856的计数勘误详见真实报告。

# Real-agent pilot v1 — prospective protocol

Status: implementation/offline validation only; real model calls NOT AUTHORIZED / NOT RUN. Frozen before observing real outcomes. This is a precision/feasibility pilot, not a preregistered equivalence test.

## Data, retrieval and scoring

HotpotQA distractor validation, HF revision `1908d6afbbead072334abe2965f91bd2709910ab`; exact source SHA256 `c20b638ca82b21d04fe12e14ff417ad05153d4d215a65de54497fca4e972f7c6`. Sort all 7405 IDs by SHA256(`20261207:<id>`), take the first 50 without difficulty/outcome filtering. The first 2 and first 10 of that order define smoke/recovery subsets. `data/pilot-v1/manifest.json` lists every selected ID, hashes, attribution and URLs. No synthetic questions/answers replace this dataset.

Local corpus: deduplicated union of the selected questions' 10 distractor contexts, 500 paragraphs, fixed before execution. This is a controlled pooled candidate corpus, NOT full Wikipedia retrieval. Public gold evidence is intentionally available among candidates, with no evidence labels exposed to the agent. Corpus is fixed across all methods/questions. BM25 k1=1.5, b=.75, ASCII alphanumeric lowercase tokenization, unique query terms, exact ties broken by document content ID. Full paragraphs are indexed; returned evidence is truncated identically to 320 o200k tokens per document. Rank/index/bytes are versioned. The tokenizer is bundled, hash-verified against upstream tiktoken and requires no runtime download.

The agent receives only question ID/text. Answers, level, question type and supporting-fact labels are not provided to prompts/ranker. The local scorer alone reads the public answer. Primary correctness is normalized exact match (lowercase, remove ASCII punctuation and articles a/an/the, collapse whitespace). The model must emit JSON `{"answer":"..."}`. Invalid output is incorrect, not repaired by another model. Raw response, parsed answer, normalized prediction/gold, scorer version and validity are retained. Citation/source evidence for grading is the original answer/supporting facts in questions.json.

License: HotpotQA dataset CC-BY-SA-4.0; attribute Yang et al. (2018) and Wikipedia contributors, retain source titles, sentence arrays and source manifest. Packaged derived corpus/questions/index retain this license; code licensing is separate. Tokenizer ranks/pattern use OpenAI tiktoken MIT license, bundled alongside assets. See data/pilot-v1/ATTRIBUTION.md.

## Model and fixed agent

Single model snapshot `gpt-4.1-mini-2025-04-14`; temperature 0; JSON response mode; max output plan/read/answer = 256/384/128 tokens. Best-effort per-call `seed` comes from the saved local NumPy PCG64 state. Actual response model, system fingerprint, request ID, output termination, usage and seed are recorded. Provider model RNG/hidden state is inaccessible; determinism and byte-identical real outputs are not claimed. Exact prompts, defaults and version are in pilot-v1.json and configs/pilot-v1/pilot.yaml.

Workflow: question → plan → first retrieval (k=3) → read evidence → final retrieval → answer. Boundaries:

1. after_plan: plan complete, before retrieval1;
2. after_retrieval1: retrieval1 complete, before read;
3. after_read: read complete, before final retrieval.

A sets ONLY final retrieval top_k=3; B sets ONLY final retrieval top_k=8. Planning, read, model, retries, corpus, ranking, context limit, scorer and timeouts do not depend on arm. Treatment is not put in a prompt before final retrieval. Every affected downstream operation is rerun. No cross-branch model/tool output cache exists. Same-job call deduplication is permitted only for identical stage, seed, full input, model/config and attempt after budget pause. This is not reuse under an altered intervention.

Snapshots contain complete messages, plan/notes, first evidence, queries, cursor, pending/executed steps and local RNG. Model/prompt/dataset/index/source identities accompany each snapshot. SHA256 integrity is checked; forks are independent copies. This fixed state machine does not claim arbitrary external-state or general LangGraph subgraph capture support.

## Schedule

- Smoke: 2 fixed questions, 1 full A and B each, 1 prefix per question with A/B continuations from all 3 boundaries. 4 full runs + 2 prefixes + 12 suffixes; 30 model calls absent retries.
- Recovery: 10 fixed questions, 1 prefix each, paired normal-in-memory and saved/restored continuation under A at each boundary. 10 prefixes + 60 continuations; 120 calls absent retries. Same prefix is generated only to after_read, capturing all 3 boundaries. Original boundary objects are retained as independent normal paths. If a process stops before an unfinished normal path, reconstruct the unaffected prefix from its EXACT saved raw calls, without snapshot state and without new API calls; label this separately. Missing exact raw evidence fails closed. Normal paths are never silently replaced with SnapshotStore.restore().
- Main reference: 50 × 6 full runs = 300. Within each question, seeded randomized balanced assignment has exactly 3 A/3 B. Each execution begins at question; local seeds are independently derived from distinct run identifiers.
- Main snapshot: 50 × 3 prefixes = 150, each captured sequentially at all 3 boundaries without restarting earlier work. Each boundary forks one A and one B = 900 suffixes. Arm execution order is randomized within question/prefix/boundary. Main uses 2700 model calls without retries; all stages total 2850.

Jobs have deterministic IDs from config/stage/question/method/prefix/checkpoint/arm/kind. Entire schedule is persisted before running. Queued, paused, interrupted, blocked and failed jobs remain in records. Completed jobs are not rerun. Known failed/interrupted jobs are terminal observations, not selectively replaced. Crash-ambiguous paid calls retain reservation and are not automatically duplicated. Uncommitted in-flight jobs are marked interrupted on resume. Failures at earlier boundaries block unavailable descendants; earlier successfully captured boundaries remain available.

## Gates and failures

Offline validation precedes real smoke. Real recovery requires smoke gate; real main requires recovery gate, all in the same exact manifest. Gates require successful execution, same initial state and suffix step order, and independent normal construction; real answer equality is NOT a gate. Offline checks additionally require state/output/order equality. Failed gates stop progression; report them, fix causes and version a new run, never delete failures to force a pass. Resume is allowed only with identical protocol/data/source/dependency manifest. Changed protocols use new directories. JSONL-only analysis does not require the original environment or a model credential.

Shared policy: 60-second timeout, at most 2 attempts for explicit 429/500/502/503/504 responses, 1-second fixed retry delay; no model-based repair. Transport timeouts/errors may already be billed and are terminal unknown-billing failures, not automatically retried. Model output/JSON errors are terminal workflow failures (or incorrect final answers). Exact same policies apply to every method.

## Estimands and uncertainty

Reference: B accuracy minus A accuracy over ALL scheduled questions/runs, operational failure scored incorrect (ITT). Downstream failure is retained in the denominator. Separately report failed/blocked rates and conservative unknown-answer effect bounds. A failed prefix's unavailable descendants are visible, not silently deleted.

Snapshot contrast: B minus A among prefixes reaching that boundary, retaining downstream failures as incorrect. Report reach rates/reasons at each boundary for both reference and prefixes. Complete-case target differs from ITT if reach fails. Method delta is withheld whenever full/prefix boundary reach or complete-panel requirements fail. Even the conservative guard cannot prove population exchangeability under provider drift; state this limitation. Generalization is conditional on this fixed corpus/model/workflow and task sampling assumption.

Bootstrap unit is QUESTION: each of 10000 seeded draws samples 50 question IDs with replacement and retains that question's entire method/prefix/checkpoint/arm/failure panel. Compute all ATEs and snapshot-minus-reference differences with the SAME draws, including reference uncertainty/covariance. Never count 3 prefixes or 6 branches as independent questions. Report point estimates, percentile 95% intervals and bootstrap SE. Incomplete scheduled panels have no primary ATE estimate.

Planning target ±0.02 is not a noninferiority/equivalence claim. If a difference interval extends outside the band, say evidence insufficient; lack of significance never establishes equivalence. Even an interval wholly in the band is descriptive pilot precision only, not confirmatory proof. Primary endpoints and three checkpoint comparisons are exploratory pilot contrasts; intervals are pointwise, not familywise.

Recovery analysis reports per-boundary normal/restored correctness frequencies, paired accuracy-difference intervals, call/step patterns, snapshot load failures versus downstream continuation failures, and state comparisons. Ten question pairs cannot establish equality of stochastic answer distributions.

## Cost and future-study planning

Every provider attempt reserves budget transactionally BEFORE HTTP. Capture actual input/output/cached token usage when available. Cached input is a subset of input and is priced once. Unknown HTTP/transport billing retains full conservative reservation and unknown token counts; no claim that failed requests cost zero. Costs are token × configured price estimates, NOT invoice totals. Price source and configured date/rate are saved; current price must be confirmed before approval. Provider billing differences can exceed estimates; the hard stop controls recorded estimated/reserved spend.

Measure model/retrieval/save/restore duration, retries/failures and snapshot bytes. First snapshot campaign charges each common prefix and all 3 saves ONCE, plus all suffixes. For additive checkpoint attribution, allocate common-prefix total equally 1/3; do not interpret this as standalone cost. Standalone checkpoint plans include only prefix steps through that boundary, its own save and its A/B suffixes; USD is reconstructed from measured calls, elapsed time is explicitly a component projection. Additional candidate reuse keeps the existing A and adds one new treatment continuation per existing prefix, using measured B suffix cost as an explicitly labelled proxy. Report full-run reference separately, snapshot first campaign separately, and whole campaign including smoke/recovery.

No budget/precision curve is inferred from one allocation. If real pilot completed and populations are comparable, estimate new independent question count for a 0.02 CI half-width from joint-bootstrap task variance (normal approximation), and multiply measured reference + standalone snapshot per-question cost. This is exploratory sample-size/budget planning, not equivalence-test power. Zero/unstable variance, population mismatch or incomplete real data yields no reliable projection. More repetitions never increase the independent question count.

No real calls will run until the user explicitly approves paid execution. Default cap $20 across all stages, credentials only from OPENAI_API_KEY, never committed/logged. Price/token planning assumptions and conservative per-stage bounds are in budget-estimate.json.
