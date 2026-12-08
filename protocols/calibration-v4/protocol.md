# V4: finite-sample bounded-outcome baseline

This version is an offline answer-contrast baseline, not a production replacement. It addresses bootstrap studentization failure without choosing another asymptotic pivot. All older estimates, raw records, protocols and production code remain unchanged.

## Fixed construction and assumptions

For iid question-level contrasts X in a fixed known interval [a,b], with unbiased sample variance S² and fixed n>=2, use the two-sided empirical Bernstein half-width

`sqrt(2 S² log(4/alpha)/n) + 7 (b-a) log(4/alpha)/(3(n-1))`.

Apply Maurer–Pontil (2009), Theorem 4, to normalized X and 1-X at one-sided error alpha/2 each; take the union bound. Intersect with the known parameter support. Alpha=.05. Variance zero leaves a positive additive term, so no bootstrap SE division or degenerate-resample failure exists. This is an existing concentration result, not a new theorem or novelty claim.

Assumptions matter: independent identically distributed question clusters, known bounded contrast, fixed sample size. Within-question dependencies are allowed inside the contrast. This does not prove exact validity for adaptive sampling, a fixed finite benchmark population under arbitrary sampling, dependence between questions, or unavailable model randomness. Eligible-question conditional effects require iid eligible clusters with the correctly weighted oracle. Pre-boundary population mismatch withholds method differences. Runtime failures remain part of the scored outcome. Pointwise intervals are not simultaneous intervals for all methods/scenarios.

## Precommitted calibration and precision

The machine protocol freezes the script hash, inherited source hash, all old17 scenarios plus two predeclared n600 precision settings, and new namespaced64-bit seeds. Debug30, validation5000 simulations/cell. No iterative seed/method search after validation.

Across56 applicable effect metrics, 5000 repetitions reduce the coverage-only probability of a false block at exactly95% true coverage to at most approximately0.15% by union bound. This is a Monte Carlo gate operating calculation, not an outcome confidence guarantee. Availability, bias and false-positive gates remain separately checked; high true conservatism does not imply nominal calibration or useful precision.

Retain the original coverage Wilson lower >=.93, null false-positive Wilson upper <=.07, complete eligible-interval availability, and bias tolerance max(.01,3MCSE). Report coverage/MC intervals, failures, oracle bias/RMSE, interval width and precision fraction. Population and sample-conditional oracles remain distinct.

Precision is a separate gate: in BOTH fixed n600 settings, at least90% of method-difference intervals must have UNCLIPPED half-width <=.02. Do not use clipping at parameter boundaries to manufacture precision. Failing precision blocks usefulness even if coverage passes. No equivalence inference is attempted.

## Explicit exclusions

Costs have no proven fixed population support here. Do not apply the answer bound to cost differences or ratios, invent a cost cap, or claim that cost inference is repaired. Production eligibility remains false regardless of calibration results. No paid model calls are authorized or performed by this script. Empirical Bernstein may be far too wide for the original sample budget: that is a result, not a reason to change thresholds.

## Reproduce

```
uv run python scripts/calibration_v4.py --tier debug --output artifacts/calibration-v4-debug
uv run python scripts/calibration_v4.py --tier validation --output artifacts/calibration-v4-validation
```

Raw per-replicate JSONL retains seed/spec hash, population/conditional oracles, answer contrasts' interval summaries and failure counts. Seed plus frozen generator reconstructs panels. Resume completed rows; reject corrupt interior/spec changes. Keep predeclared empty/noncomparable cases visible. Use a new version after any method change.
