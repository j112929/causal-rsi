# Confirmation v2 prospective protocol

Locked before independent-validation simulations and before new real outcomes. The late checkpoint was selected exploratorily from pilot v1. No old pilot assets are overwritten; freeze.json records their exact hashes. No old API-budget authorization applies here.

## Fixed experiment

One model: gpt-4.1-mini-2025-04-14; temperature 0; exact original prompts/scorer, output/input caps, retry and timeout rules. Fixed workflow: plan → retrieval1(k=3) → read → final retrieval → answer. A/B changes only final k=3/8. Snapshot only after_read; each prefix runs once to that boundary and saves one snapshot. Full method starts from the question on every run. No downstream responses are shared across branches or methods. Only exact same-job request deduplication on resume is allowed.

642 new questions from the pinned HotpotQA validation source, excluding all old50 IDs. Rank eligible IDs by SHA256(20261208:id), use disjoint first2 smoke, next40 cost, next600 confirmation. No outcome/difficulty filtering. Public IDs, gold and evidence remain local; only ID/question and unlabelled retrieval evidence enter the agent. Selected-question validation/model-training contamination is not claimed absent.

The corpus is the deduplicated contexts of all7405 validation questions (66635 paragraphs), prepared independently of cohort outcomes. Same BM25/index/token truncation as v1. This enlarged pool changes difficulty, so old variance/fees are not guarantees. Corpus/index hashes are fixed. Shared one-time preparation time/bytes are recorded separately, not charged only to one method.

Per question: 6 full runs, randomized3A/3B; 3 independent prefixes, each forked A/B after_read. Methods are run in separate blocks and exactly balanced randomized first-method order within each cohort. Physical method costs include ALL their jobs; no three-checkpoint decomposition or prefix 1/3 sharing is used.

Cache policy: prompt_cache_key namespace by study/phase/method, included in the actual request hash and ledger; this is routing/accounting control, not cache disabling. The chosen Chat Completions/model combination has not been proven to support cache disabling. No silent API/model switch is permitted. Log actual cached input; report observed usage-priced fees and explicitly hypothetical no-cache price normalization. Provider cache and service-time effects remain limitations.

## Statistical estimands and intervals

Primary target: equally weighted independent-question mean of B−A contrasts. Under the complete balanced actual design this equals the pooled B mean minus A mean. All downstream runtime failures are scored incorrect, not deleted. Snapshot conditional effects use questions/prefixes reaching after_read; missing-boundary populations do not get a method-difference CI. Report all failed/blocked/queued jobs and reach reasons. Incomplete panels have no primary result.

Keep the old joint question-percentile method as a comparison. All bootstrap statistics share the SAME question-ID draws, preserving reference and prefix/method covariance. Primary candidate fixed BEFORE validation: question-cluster t interval, with a bounded Hoeffding fallback when fewer than10 nonzero contrasts, fewer than10 non-boundary contrasts or zero variance. Bounds are [-1,1] for ATE and [-2,2] for method difference. Conservative fallback width/rate are explicit; overcoverage is not claimed exact nominal95% calibration. Adaptive hybrid coverage is evaluated empirically, not assumed guaranteed.

Cost: paired question mean difference and ratio-of-means influence-function t intervals, plus common-question percentile bootstrap intervals. Degenerate cost-ratio variance does not produce a falsely precise population CI. Keep actual usage/cache, retry/unknown-reservation costs, model/retrieval/save/restore time, snapshot bytes, and total wall time.

Precision target: pointwise95% CI half-width .02. No equivalence test, alpha/power claim, or assertion that a half-width of2pp implies containment in ±2pp. Confirmation size600 is fixed before new outcomes; original383–516 calculation was only a preliminary half-width heuristic. Do not extend sampling until passing. New calibration/cost40 questions are never reused as confirmation600 questions.

## Known-oracle calibration

Exact17-cell grid is in protocol.json: null/positive/negative effects, heterogeneity, strong shared-prefix correlation, n50/200/500, r1/3/5, unequal prefix counts, rare outcomes, borderline sparsity, near-zero variance, pre-boundary failure, differential runtime failure, known method bias and null cost effect.

SCM has sampled binary task type, sampled prefix mechanism, correlated branch noise and explicit reach. Runtime-failure probabilities are folded into the Bernoulli SCORED-outcome mechanism, hence failures count zero. Population oracles exactly enumerate task type and prefix mechanism; snapshot population weights reflect task eligibility after prefix failure. Legacy run-weighted conditional oracle and primary question-weighted conditional oracle are different where applicable. Realized-task/prefix conditional oracle is recorded separately and is NEVER substituted for population truth to improve apparent coverage.

Debug:30 simulations/cell with separate seed. Independent validation:2000/cell, fixed seed8261208 plus deterministic cell offsets;499 bootstrap draws/replicate for the percentile comparison. Seeds/thresholds are not adapted after observing validation. Generation seed and exact source/spec hashes allow raw reconstruction. Interrupted calibration resumes from committed JSONL records, tolerating only an incomplete last line.

Report population bias/RMSE, bias Monte Carlo SE/CI, interval width/availability, coverage with Wilson CI and Monte Carlo SE, and null rejection with Wilson CI. Unavailable eligible intervals count as uncovered. Pre-boundary incomparable deltas are withheld and their guard is tested, not reported as successful coverage.

Gate: every applicable primary validation cell must have availability1, coverage Wilson lower bound>=.93, absolute bias<=max(.01,3MCSE), and null-rejection Wilson upper<=.07. These are declared empirical tolerance gates, NOT a theorem of uniform95% coverage. Width and fallback conservatism are separately reported. Failed applicable cells block confirmatory effect inference; failed cost calibration blocks cost intervals. No adjusting thresholds/scenarios/seeds to obtain a pass.

## Paid execution order and bounds

Offline validation → independent statistical validation → prospective budget → new paid approval → smoke → cost40 → confirmation600. Old$20 authority is not read or honored. CLI requires --approve-new-paid, matching offline/source/dependency/data proofs, actual validation tier, statistical gate for confirmation, and successful earlier execution gates. Namespaces, methods and question assignments are stable across resume. Terminal failures are retained; ambiguous paid attempts are not silently duplicated. Budget is reserved transactionally before HTTP.

Expected19260 calls with no retries: smoke60, cost1200, confirmation18000. Per question9plan+9read+12answer. Rate-based projection from v1 is illustrative only; enlarged corpus and cache may change costs. Default NEW estimated-ledger cap$20 may pause before completion under the all-token-cap/all-attempt conservative bound (~$115). No new call is authorized by this protocol itself. Runtime projection uses previous measured per-call time and remains uncertain.

Real execution is NOT RUN until separately approved. No recursive improvement, automatic promotion or model training is implemented.
