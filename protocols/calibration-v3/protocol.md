# Calibration v3: independent offline bootstrap-t candidate

This is a method-development revision prompted by v2's three failed empirical gates. It does not revise v2 evidence, authorize paid calls, or qualify the candidate for the real experiment. V2 production gates remain unchanged.

## Frozen before execution

`protocol.json` commits the candidate script SHA256, full inherited configuration, all 17 unchanged SCMs, 2,000 independent replicates per cell and 499 bootstrap draws. Debug seed 17261208 and validation seed 18261208 differ from both previous seeds. The script rejects a changed identity. All cells are retained regardless of outcome; no replacement seeds, threshold relaxation, or selective repetition are allowed.

## Candidate and reason

V2's three failed coverage metrics had mean standard errors close to exact population sampling SD. There was no established coding error that would justify correcting the old result. Bootstrap-t is an alternative asymptotic interval construction that can capture departures from a fixed symmetric t approximation; it is a candidate, not an assumed improvement.

Each bootstrap draw resamples independent question clusters, retaining the entire task contrast and paired cost vector. For mean contrasts, invert the equal-tail quantiles of `(bootstrap mean - observed mean) / bootstrap SE` using observed SE. For cost ratio, recompute each resampled ratio and its influence SE before pivot inversion. The nominal confidence level stays 95%. ATE/delta interval endpoints are intersected with their known support.

V2's conservative bounded fallback remains for sparse/zero-variance answer contrasts. This hybrid rule has no universal finite-sample 95% theorem. Zero-variance studentization draws are not silently dropped: the interval becomes unavailable and fails availability checks. Costs have no asserted bounded population support; no fictitious cost concentration guarantee is used. Incomparable reach populations continue to withhold method differences.

## Evaluation and non-adaptation

Use the same population oracles, bias/RMSE, MC Wilson uncertainty, availability, false-positive, width and fallback reports. Gates remain Wilson coverage lower bound >= .93, null rejection upper bound <= .07, complete availability and bias within max(.01,3 MCSE). Multiple-cell gate behavior is a limitation, not grounds to change thresholds after results.

Retain legacy percentile comparison. Compare v2 hybrid and v3 bootstrap-t on the same new generated panels as a paired diagnostic, with MC uncertainty for coverage and width differences. Old validation is historical development evidence; the new seeds are independent assessment, not evidence of performance beyond these SCMs. Report failures as failures. Conservative fallback coverage must be read alongside interval width.

## Reproduction

```
uv run python scripts/calibration_v3.py --tier debug --output artifacts/calibration-v3-debug
uv run python scripts/calibration_v3.py --tier validation --output artifacts/calibration-v3-validation
```

Raw JSONL records retain generation seeds and protocol/source identities. Identical completed cells can resume/rebuild; changes require a new version/output directory. The script uses a scoped in-process offline adapter and does not edit the v2 package or its real-call gate. New diagnostics added after this protocol cannot change candidate intervals or acceptance decisions.
