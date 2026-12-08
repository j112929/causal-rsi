# Statistical calibration

Tier: validation; real calls: 0; confirmation gate: False

Population-oracle coverage with Monte Carlo Wilson intervals. Sample-conditional truths are recorded separately, never substituted. Conservative intervals are judged for coverage and separately penalized by their reported width. No thresholds or seeds were tuned after validation.

| Cell | Metric | Primary coverage [MC CI] | Legacy coverage | Primary width | Gate |
|---|---|---|---|---|---|
| null_n50 | full_ate | 0.955 [0.9444626753715428, 0.9627947286497984] | 0.946 | 0.2240 | True |
| null_n50 | snapshot_ate | 0.946 [0.9352121487009428, 0.9550778451241795] | 0.942 | 0.1387 | True |
| null_n50 | effect_difference | 0.945 [0.9335871935538155, 0.9537085514131508] | 0.938 | 0.2636 | True |
| null_n50 | cost_difference | 0.946 [0.9352121487009428, 0.9550778451241795] | n/a | 0.0363 | True |
| null_n50 | cost_ratio | 0.951 [0.9406443633026174, 0.9596264600496924] | n/a | 0.0164 | True |
| positive_n50 | full_ate | 0.952 [0.941188999747906, 0.9600799065571227] | 0.9375 | 0.2199 | True |
| positive_n50 | snapshot_ate | 0.957 [0.9466510236907605, 0.9645987121414558] | 0.9465 | 0.1642 | True |
| positive_n50 | effect_difference | 0.952 [0.9417339082484886, 0.9605330810092587] | 0.9445 | 0.2744 | True |
| positive_n50 | cost_difference | 0.949 [0.9379251286390553, 0.957355279949661] | n/a | 0.0363 | True |
| positive_n50 | cost_ratio | 0.959 [0.9493936413450844, 0.9668465092507253] | n/a | 0.0164 | True |
| negative_n50 | full_ate | 0.941 [0.9292636881836288, 0.9500473931615875] | 0.93 | 0.2161 | False |
| negative_n50 | snapshot_ate | 0.954 [0.9433703066271122, 0.9618909314887916] | 0.9395 | 0.1623 | True |
| negative_n50 | effect_difference | 0.945 [0.9335871935538155, 0.9537085514131508] | 0.9335 | 0.2706 | True |
| negative_n50 | cost_difference | 0.949 [0.9384684614587506, 0.9578100300826842] | n/a | 0.0363 | True |
| negative_n50 | cost_ratio | 0.948 [0.9373820458455555, 0.9569002797904418] | n/a | 0.0164 | True |
| null_n200 | full_ate | 0.948 [0.9373820458455555, 0.9569002797904418] | 0.946 | 0.1099 | True |
| null_n200 | snapshot_ate | 0.947 [0.9357542643143575, 0.9555338124634838] | 0.945 | 0.0684 | True |
| null_n200 | effect_difference | 0.935 [0.9238775789943181, 0.9454526728237107] | 0.931 | 0.1293 | False |
| null_n200 | cost_difference | 0.949 [0.9379251286390553, 0.957355279949661] | n/a | 0.0179 | True |
| null_n200 | cost_ratio | 0.954 [0.9439163444279337, 0.9623429766406886] | n/a | 0.0080 | True |
| positive_n500 | full_ate | 0.954 [0.9439163444279337, 0.9623429766406886] | 0.9475 | 0.0690 | True |
| positive_n500 | snapshot_ate | 0.956 [0.9455562350551857, 0.963697334871593] | 0.9575 | 0.0490 | True |
| positive_n500 | effect_difference | 0.946 [0.9346702670259672, 0.9546216438464366] | 0.944 | 0.0846 | True |
| positive_n500 | cost_difference | 0.952 [0.941188999747906, 0.9600799065571227] | n/a | 0.0113 | True |
| positive_n500 | cost_ratio | 0.953 [0.9422790928066448, 0.9609859794038215] | n/a | 0.0051 | True |
| heterogeneous | full_ate | 0.952 [0.941188999747906, 0.9600799065571227] | 0.945 | 0.1119 | True |
| heterogeneous | snapshot_ate | 0.949 [0.9379251286390553, 0.957355279949661] | 0.9505 | 0.0852 | True |
| heterogeneous | effect_difference | 0.956 [0.9455562350551857, 0.963697334871593] | 0.954 | 0.1214 | True |
| heterogeneous | cost_difference | 0.953 [0.9428245575283536, 0.9614385976348312] | n/a | 0.0179 | True |
| heterogeneous | cost_ratio | 0.953 [0.9428245575283536, 0.9614385976348312] | n/a | 0.0081 | True |
| high_prefix_correlation | full_ate | 0.947 [0.9362966169363571, 0.9559895427942027] | 0.939 | 0.2227 | True |
| high_prefix_correlation | snapshot_ate | 1.000 [0.9980829527187471, 1.0] | 0.9675 | 0.7672 | True |
| high_prefix_correlation | effect_difference | 0.954 [0.9439163444279337, 0.9623429766406886] | 0.946 | 0.2276 | True |
| high_prefix_correlation | cost_difference | 0.951 [0.9400999950103996, 0.9591727453891916] | n/a | 0.0364 | True |
| high_prefix_correlation | cost_ratio | 0.949 [0.9379251286390553, 0.957355279949661] | n/a | 0.0164 | True |
| unequal_prefix_counts | full_ate | 0.955 [0.9450093040187734, 0.9632461829552864] | 0.952 | 0.1094 | True |
| unequal_prefix_counts | snapshot_ate | 0.954 [0.9439163444279337, 0.9623429766406886] | 0.941 | 0.0910 | True |
| unequal_prefix_counts | effect_difference | 0.950 [0.9390120477558319, 0.9582645267383219] | 0.947 | 0.1423 | True |
| unequal_prefix_counts | cost_difference | 0.955 [0.9444626753715428, 0.9627947286497984] | n/a | 0.0179 | True |
| unequal_prefix_counts | cost_ratio | 0.958 [0.9477470814477519, 0.9654988202899019] | n/a | 0.0080 | True |
| one_repetition | full_ate | 0.954 [0.9433703066271122, 0.9618909314887916] | 0.952 | 0.3855 | True |
| one_repetition | snapshot_ate | 0.970 [0.961017288093073, 0.9761826045098307] | 0.957 | 0.3760 | True |
| one_repetition | effect_difference | 0.957 [0.9466510236907605, 0.9645987121414558] | 0.948 | 0.4712 | True |
| one_repetition | cost_difference | 0.955 [0.9444626753715428, 0.9627947286497984] | n/a | 0.0364 | True |
| one_repetition | cost_ratio | 0.949 [0.9384684614587506, 0.9578100300826842] | n/a | 0.0164 | True |
| five_repetitions | full_ate | 0.955 [0.9450093040187734, 0.9632461829552864] | 0.953 | 0.0847 | True |
| five_repetitions | snapshot_ate | 0.945 [0.9335871935538155, 0.9537085514131508] | 0.9435 | 0.0602 | True |
| five_repetitions | effect_difference | 0.953 [0.9428245575283536, 0.9614385976348312] | 0.9465 | 0.1040 | True |
| five_repetitions | cost_difference | 0.952 [0.9417339082484886, 0.9605330810092587] | n/a | 0.0179 | True |
| five_repetitions | cost_ratio | 0.950 [0.9395558910656043, 0.958718766381268] | n/a | 0.0081 | True |
| rare_binary | full_ate | 0.994 [0.9889104708274777, 0.9961974035059259] | 0.911 | 0.3568 | True |
| rare_binary | snapshot_ate | 1.000 [0.9980829527187471, 1.0] | 0.861 | 0.3839 | True |
| rare_binary | effect_difference | 0.982 [0.9751819578651546, 0.9869700085557176] | 0.949 | 0.4745 | True |
| rare_binary | cost_difference | 0.949 [0.9384684614587506, 0.9578100300826842] | n/a | 0.0179 | True |
| rare_binary | cost_ratio | 0.949 [0.9384684614587506, 0.9578100300826842] | n/a | 0.0080 | True |
| borderline_sparse | full_ate | 0.956 [0.946103473295914, 0.9641481795835832] | 0.9535 | 0.0353 | True |
| borderline_sparse | snapshot_ate | 0.970 [0.961017288093073, 0.9761826045098307] | 0.9595 | 0.0474 | True |
| borderline_sparse | effect_difference | 0.963 [0.9532479878280717, 0.9699787434367695] | 0.959 | 0.0438 | True |
| borderline_sparse | cost_difference | 0.956 [0.9455562350551857, 0.963697334871593] | n/a | 0.0179 | True |
| borderline_sparse | cost_ratio | 0.948 [0.9368392097083903, 0.9564450329748885] | n/a | 0.0080 | True |
| near_zero_variance | full_ate | 1.000 [0.9980829527187471, 1.0] | 1.0 | 0.7683 | True |
| near_zero_variance | snapshot_ate | 1.000 [0.9980829527187471, 1.0] | 1.0 | 0.7683 | True |
| near_zero_variance | effect_difference | 1.000 [0.9980829527187471, 1.0] | 1.0 | 1.5365 | True |
| near_zero_variance | cost_difference | 0.936 [0.924415334123301, 0.9459130006474465] | n/a | 0.0363 | False |
| near_zero_variance | cost_ratio | 0.951 [0.9400999950103996, 0.9591727453891916] | n/a | 0.0164 | True |
| pre_boundary_failure | full_ate | 0.951 [0.9400999950103996, 0.9591727453891916] | 0.9465 | 0.1105 | True |
| pre_boundary_failure | snapshot_ate | 0.955 [0.9450093040187734, 0.9632461829552864] | 0.949 | 0.0971 | True |
| pre_boundary_failure | cost_difference | 0.953 [0.9422790928066448, 0.9609859794038215] | n/a | 0.0179 | True |
| pre_boundary_failure | cost_ratio | 0.957 [0.9466510236907605, 0.9645987121414558] | n/a | 0.0081 | True |
| differential_runtime_failure | full_ate | 0.959 [0.9488444508284485, 0.9663976168146428] | 0.954 | 0.1101 | True |
| differential_runtime_failure | snapshot_ate | 0.950 [0.9390120477558319, 0.9582645267383219] | 0.9445 | 0.0732 | True |
| differential_runtime_failure | effect_difference | 0.962 [0.9521448929760086, 0.9690856723833952] | 0.9555 | 0.1322 | True |
| differential_runtime_failure | cost_difference | 0.955 [0.9444626753715428, 0.9627947286497984] | n/a | 0.0179 | True |
| differential_runtime_failure | cost_ratio | 0.954 [0.9439163444279337, 0.9623429766406886] | n/a | 0.0081 | True |
| known_method_difference | full_ate | 0.950 [0.9390120477558319, 0.9582645267383219] | 0.9455 | 0.0689 | True |
| known_method_difference | snapshot_ate | 0.948 [0.9373820458455555, 0.9569002797904418] | 0.9435 | 0.0503 | True |
| known_method_difference | effect_difference | 0.953 [0.9428245575283536, 0.9614385976348312] | 0.9485 | 0.0852 | True |
| known_method_difference | cost_difference | 0.949 [0.9379251286390553, 0.957355279949661] | n/a | 0.0113 | True |
| known_method_difference | cost_ratio | 0.952 [0.9417339082484886, 0.9605330810092587] | n/a | 0.0051 | True |
| cost_null | full_ate | 0.949 [0.9384684614587506, 0.9578100300826842] | 0.944 | 0.1102 | True |
| cost_null | snapshot_ate | 0.949 [0.9379251286390553, 0.957355279949661] | 0.9495 | 0.0685 | True |
| cost_null | effect_difference | 0.950 [0.9390120477558319, 0.9582645267383219] | 0.9455 | 0.1299 | True |
| cost_null | cost_difference | 0.945 [0.9341286162883302, 0.9541652116313546] | n/a | 0.0080 | True |
| cost_null | cost_ratio | 0.947 [0.9357542643143575, 0.9555338124634838] | n/a | 0.0080 | True |

Failed cells: negative_n50, null_n200, near_zero_variance

Any failed applicable validation cell blocks confirmatory effect inference. Debug results cannot unlock paid confirmation. Raw per-replicate records retain oracles, failures and intervals.
