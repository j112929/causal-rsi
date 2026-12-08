# Calibration v3: independent assessment

**Offline validation: 17 cells × 2000 = 34000 simulations. Passed cells: 7/17. Overall gate: False. Real calls: 0. Production inference remains BLOCKED.**

The bootstrap-t candidate was frozen before debug/validation. Thresholds, 17 scenarios and repetitions were retained; new validation seeds are disjoint from the previous 34,000 and unique within this assessment. Previous evidence and the v2 production estimator were not edited. A scoped offline adapter runs the candidate; no new model calls or real experiment authorization are implied.

## Failed metrics

| Scenario | Metric | Coverage | MC 95% interval | False positive | Available |
|---|---|---:|---|---:|---:|
| null_n50 | snapshot_ate | 0.9400 | [0.9287241955068142, 0.9495888028856831] | 0.06 | 2000/2000 |
| null_n200 | full_ate | 0.9410 | [0.9298033851481022, 0.9505057791498326] | 0.059 | 2000/2000 |
| high_prefix_correlation | effect_difference | 0.9380 | [0.9265682210429609, 0.9477524455386614] | 0.062 | 2000/2000 |
| unequal_prefix_counts | snapshot_ate | 0.9375 | [0.9260297152353921, 0.9472928683935117] | None | 2000/2000 |
| one_repetition | snapshot_ate | 0.9540 | [0.9439163444279337, 0.9623429766406886] | None | 1996/2000 |
| five_repetitions | cost_difference | 0.9395 | [0.9281849047504189, 0.9491300106893599] | None | 2000/2000 |
| rare_binary | effect_difference | 0.9700 | [0.9615758302685606, 0.9766221452870616] | 0.028542814221331998 | 1997/2000 |
| borderline_sparse | full_ate | 0.9395 | [0.9281849047504189, 0.9491300106893599] | None | 2000/2000 |
| borderline_sparse | snapshot_ate | 0.9385 | [0.9271069197684702, 0.9482118297658712] | None | 1994/2000 |
| borderline_sparse | effect_difference | 0.9395 | [0.9281849047504189, 0.9491300106893599] | 0.0605 | 2000/2000 |
| pre_boundary_failure | cost_ratio | 0.9410 | [0.9298033851481022, 0.9505057791498326] | None | 2000/2000 |
| differential_runtime_failure | effect_difference | 0.9400 | [0.9287241955068142, 0.9495888028856831] | None | 2000/2000 |
| differential_runtime_failure | cost_ratio | 0.9410 | [0.9298033851481022, 0.9505057791498326] | None | 2000/2000 |

## Paired comparison on the NEW panels

This compares v2 hybrid-t against v3 bootstrap-t on identical generated question panels. The historical v2 validation is not a paired comparator. Coverage changes have paired Monte Carlo SE/intervals; diagnostics are descriptive, unadjusted and cannot change the frozen gate. Sparse fallback intervals are unchanged. Point estimates on a given panel are unchanged. Aggregate bias/RMSE can differ when interval availability changes, so that is not a point-estimator improvement. Width comparisons retain only jointly available intervals; coverage counts unavailable intervals as uncovered.

| Scenario | Metric | V2 coverage | V3 coverage | Change [paired MC CI] | V2 width | V3 width |
|---|---|---:|---:|---|---:|---:|
| null_n50 | snapshot_ate | 0.9480 | 0.9400 | -0.0080 [-0.01317509996326785, -0.002824900036732151] | 0.1388 | 0.1380 |
| null_n50 | effect_difference | 0.9480 | 0.9435 | -0.0045 [-0.010127622843566785, 0.0011276228435667859] | 0.2630 | 0.2611 |
| positive_n50 | effect_difference | 0.9540 | 0.9490 | -0.0050 [-0.009797195695744717, -0.00020280430425528417] | 0.2753 | 0.2729 |
| negative_n50 | effect_difference | 0.9505 | 0.9500 | -0.0005 [-0.00540117644706683, 0.004401176447066831] | 0.2697 | 0.2679 |
| null_n200 | full_ate | 0.9445 | 0.9410 | -0.0035 [-0.007989426207639113, 0.0009894262076391136] | 0.1100 | 0.1090 |
| null_n200 | effect_difference | 0.9500 | 0.9460 | -0.0040 [-0.008995212034702414, 0.0009952120347024125] | 0.1299 | 0.1286 |
| positive_n500 | effect_difference | 0.9550 | 0.9490 | -0.0060 [-0.0103758913849302, -0.0016241086150697989] | 0.0845 | 0.0837 |
| heterogeneous | effect_difference | 0.9520 | 0.9455 | -0.0065 [-0.011392935377491118, -0.0016070646225088813] | 0.1215 | 0.1204 |
| high_prefix_correlation | effect_difference | 0.9400 | 0.9380 | -0.0020 [-0.006997519825093352, 0.002997519825093352] | 0.2288 | 0.2276 |
| unequal_prefix_counts | snapshot_ate | 0.9445 | 0.9375 | -0.0070 [-0.011587505139147077, -0.002412494860852923] | 0.0912 | 0.0904 |
| unequal_prefix_counts | effect_difference | 0.9585 | 0.9545 | -0.0040 [-0.007663547186675026, -0.0003364528133249739] | 0.1424 | 0.1412 |
| one_repetition | snapshot_ate | 0.9660 | 0.9540 | -0.0120 [-0.016773300430362546, -0.007226699569637456] | 0.3699 | 0.3686 |
| one_repetition | effect_difference | 0.9520 | 0.9530 | 0.0010 [-0.003383570125311303, 0.005383570125311303] | 0.4716 | 0.4687 |
| five_repetitions | effect_difference | 0.9505 | 0.9515 | 0.0010 [-0.003998096606193443, 0.005998096606193443] | 0.1038 | 0.1029 |
| five_repetitions | cost_difference | 0.9430 | 0.9395 | -0.0035 [-0.008398823270410697, 0.0013988232704106973] | 0.0179 | 0.0177 |
| rare_binary | effect_difference | 0.9865 | 0.9700 | -0.0165 [-0.02208442970477414, -0.01091557029522586] | 0.4719 | 0.4718 |
| borderline_sparse | full_ate | 0.9525 | 0.9395 | -0.0130 [-0.01796569369342577, -0.00803430630657423] | 0.0354 | 0.0351 |
| borderline_sparse | snapshot_ate | 0.9640 | 0.9385 | -0.0255 [-0.032548193975704666, -0.01845180602429533] | 0.0498 | 0.0498 |
| borderline_sparse | effect_difference | 0.9520 | 0.9395 | -0.0125 [-0.01793019507101307, -0.007069804928986932] | 0.0436 | 0.0431 |
| near_zero_variance | effect_difference | 1.0000 | 1.0000 | 0.0000 [0.0, 0.0] | 1.5365 | 1.5365 |
| pre_boundary_failure | cost_ratio | 0.9430 | 0.9410 | -0.0020 [-0.006997519825093352, 0.002997519825093352] | 0.0081 | 0.0080 |
| differential_runtime_failure | effect_difference | 0.9445 | 0.9400 | -0.0045 [-0.008768232972361418, -0.0002317670276385823] | 0.1324 | 0.1312 |
| differential_runtime_failure | cost_ratio | 0.9445 | 0.9410 | -0.0035 [-0.007989426207639115, 0.0009894262076391145] | 0.0081 | 0.0080 |
| known_method_difference | effect_difference | 0.9490 | 0.9455 | -0.0035 [-0.008776551070121258, 0.0017765510701212585] | 0.0854 | 0.0846 |
| cost_null | effect_difference | 0.9515 | 0.9485 | -0.0030 [-0.0078003994331054035, 0.0018003994331054034] | 0.1296 | 0.1286 |

## Gate-design limitation (post-hoc diagnostic)

With 2000 simulations, the coverage gate requires at least 1883 covered replicates. Even at exactly 95% true coverage, a single such gate fails with probability 3.8854%. An illustrative 80-INDEPENDENT-metric family would have probability 95.80% of at least one failure. Actual metrics are dependent, so the family number is NOT an estimated error probability for this study. This explains why a failed family gate is not automatically proof of an estimator bug; it does not reverse this gate, establish reliability, or justify retuning thresholds/seeds.

Distinguish method development from confirmation: one revised candidate and one independent assessment were completed, not repeated until success. A future protocol could size Monte Carlo repetitions from desired gate-operating characteristics before generating data. It must preserve these results and use independently fixed validation randomness. Bootstrap-t remains asymptotic; conservative fallback coverage must be read alongside width. Current evidence cannot certify universal nominal coverage, reliable cost inference, or equivalence.

## Reproduce

```bash
uv run python scripts/calibration_v3.py --tier validation --output artifacts/calibration-v3-validation
uv run python scripts/calibration_v3_compare.py --directory artifacts/calibration-v3-validation
uv run python scripts/calibration_v3_report.py --directory artifacts/calibration-v3-validation
```

Software checks: 76 tests passed; Ruff passed; mypy passed for 60 source files. Original source identity remains unchanged. Full per-cell metrics, oracle bias/RMSE, widths, fallback rates and MC uncertainty are in calibration-summary.json / calibration-report.md. Raw per-replicate JSONL is retained in the evidence archive. Paid independent costs and real new-question confirmation remain NOT RUN.

![Paired coverage comparison](paired-coverage.png)

![Effect difference width comparison](paired-width.png)
