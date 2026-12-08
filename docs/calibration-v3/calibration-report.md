# Statistical calibration

Tier: validation; real calls: 0; confirmation gate: False

Population-oracle coverage with Monte Carlo Wilson intervals. Sample-conditional truths are recorded separately, never substituted. Conservative intervals are judged for coverage and separately penalized by their reported width. No thresholds or seeds were tuned after validation.

| Cell | Metric | Primary coverage [MC CI] | Legacy coverage | Primary width | Gate |
|---|---|---|---|---|---|
| null_n50 | full_ate | 0.953 [0.9428245575283536, 0.9614385976348312] | 0.9515 | 0.2221 | True |
| null_n50 | snapshot_ate | 0.940 [0.9287241955068142, 0.9495888028856831] | 0.9485 | 0.1380 | False |
| null_n50 | effect_difference | 0.944 [0.9325050206793216, 0.9527945583822072] | 0.939 | 0.2611 | True |
| null_n50 | cost_difference | 0.951 [0.9400999950103996, 0.9591727453891916] | n/a | 0.0361 | True |
| null_n50 | cost_ratio | 0.961 [0.9515939149560819, 0.9686385674506028] | n/a | 0.0162 | True |
| positive_n50 | full_ate | 0.949 [0.9384684614587506, 0.9578100300826842] | 0.941 | 0.2183 | True |
| positive_n50 | snapshot_ate | 0.946 [0.9346702670259672, 0.9546216438464366] | 0.9415 | 0.1628 | True |
| positive_n50 | effect_difference | 0.949 [0.9384684614587506, 0.9578100300826842] | 0.945 | 0.2729 | True |
| positive_n50 | cost_difference | 0.952 [0.9417339082484886, 0.9605330810092587] | n/a | 0.0360 | True |
| positive_n50 | cost_ratio | 0.957 [0.9466510236907605, 0.9645987121414558] | n/a | 0.0162 | True |
| negative_n50 | full_ate | 0.945 [0.9341286162883302, 0.9541652116313546] | 0.9405 | 0.2152 | True |
| negative_n50 | snapshot_ate | 0.947 [0.9362966169363571, 0.9559895427942027] | 0.9395 | 0.1604 | True |
| negative_n50 | effect_difference | 0.950 [0.9395558910656043, 0.958718766381268] | 0.9385 | 0.2679 | True |
| negative_n50 | cost_difference | 0.959 [0.9488444508284485, 0.9663976168146428] | n/a | 0.0361 | True |
| negative_n50 | cost_ratio | 0.955 [0.9444626753715428, 0.9627947286497984] | n/a | 0.0163 | True |
| null_n200 | full_ate | 0.941 [0.9298033851481022, 0.9505057791498326] | 0.9375 | 0.1090 | False |
| null_n200 | snapshot_ate | 0.942 [0.9308834016573865, 0.9514219285459858] | 0.9455 | 0.0679 | True |
| null_n200 | effect_difference | 0.946 [0.9352121487009428, 0.9550778451241795] | 0.947 | 0.1286 | True |
| null_n200 | cost_difference | 0.947 [0.9357542643143575, 0.9555338124634838] | n/a | 0.0177 | True |
| null_n200 | cost_ratio | 0.952 [0.9417339082484886, 0.9605330810092587] | n/a | 0.0080 | True |
| positive_n500 | full_ate | 0.949 [0.9384684614587506, 0.9578100300826842] | 0.955 | 0.0682 | True |
| positive_n500 | snapshot_ate | 0.954 [0.9433703066271122, 0.9618909314887916] | 0.9485 | 0.0486 | True |
| positive_n500 | effect_difference | 0.949 [0.9384684614587506, 0.9578100300826842] | 0.95 | 0.0837 | True |
| positive_n500 | cost_difference | 0.945 [0.9341286162883302, 0.9541652116313546] | n/a | 0.0112 | True |
| positive_n500 | cost_ratio | 0.961 [0.9515939149560819, 0.9686385674506028] | n/a | 0.0050 | True |
| heterogeneous | full_ate | 0.948 [0.9368392097083903, 0.9564450329748885] | 0.9445 | 0.1109 | True |
| heterogeneous | snapshot_ate | 0.947 [0.9362966169363571, 0.9559895427942027] | 0.9465 | 0.0846 | True |
| heterogeneous | effect_difference | 0.946 [0.9346702670259672, 0.9546216438464366] | 0.944 | 0.1204 | True |
| heterogeneous | cost_difference | 0.951 [0.9400999950103996, 0.9591727453891916] | n/a | 0.0177 | True |
| heterogeneous | cost_ratio | 0.952 [0.941188999747906, 0.9600799065571227] | n/a | 0.0080 | True |
| high_prefix_correlation | full_ate | 0.945 [0.9341286162883302, 0.9541652116313546] | 0.931 | 0.2222 | True |
| high_prefix_correlation | snapshot_ate | 1.000 [0.9980829527187471, 1.0] | 0.9635 | 0.7669 | True |
| high_prefix_correlation | effect_difference | 0.938 [0.9265682210429609, 0.9477524455386614] | 0.932 | 0.2276 | False |
| high_prefix_correlation | cost_difference | 0.945 [0.9341286162883302, 0.9541652116313546] | n/a | 0.0361 | True |
| high_prefix_correlation | cost_ratio | 0.951 [0.9400999950103996, 0.9591727453891916] | n/a | 0.0163 | True |
| unequal_prefix_counts | full_ate | 0.958 [0.9477470814477519, 0.9654988202899019] | 0.952 | 0.1084 | True |
| unequal_prefix_counts | snapshot_ate | 0.938 [0.9260297152353921, 0.9472928683935117] | 0.9315 | 0.0904 | False |
| unequal_prefix_counts | effect_difference | 0.955 [0.9444626753715428, 0.9627947286497984] | 0.9495 | 0.1412 | True |
| unequal_prefix_counts | cost_difference | 0.948 [0.9368392097083903, 0.9564450329748885] | n/a | 0.0177 | True |
| unequal_prefix_counts | cost_ratio | 0.955 [0.9450093040187734, 0.9632461829552864] | n/a | 0.0080 | True |
| one_repetition | full_ate | 0.954 [0.9433703066271122, 0.9618909314887916] | 0.9445 | 0.3811 | True |
| one_repetition | snapshot_ate | 0.954 [0.9439163444279337, 0.9623429766406886] | 0.9605 | 0.3686 | False |
| one_repetition | effect_difference | 0.953 [0.9428245575283536, 0.9614385976348312] | 0.949 | 0.4687 | True |
| one_repetition | cost_difference | 0.954 [0.9433703066271122, 0.9618909314887916] | n/a | 0.0361 | True |
| one_repetition | cost_ratio | 0.958 [0.9482955994324272, 0.965948385257945] | n/a | 0.0162 | True |
| five_repetitions | full_ate | 0.948 [0.9373820458455555, 0.9569002797904418] | 0.9455 | 0.0839 | True |
| five_repetitions | snapshot_ate | 0.947 [0.9357542643143575, 0.9555338124634838] | 0.945 | 0.0597 | True |
| five_repetitions | effect_difference | 0.952 [0.941188999747906, 0.9600799065571227] | 0.9455 | 0.1029 | True |
| five_repetitions | cost_difference | 0.940 [0.9281849047504189, 0.9491300106893599] | n/a | 0.0177 | False |
| five_repetitions | cost_ratio | 0.942 [0.9308834016573865, 0.9514219285459858] | n/a | 0.0080 | True |
| rare_binary | full_ate | 0.992 [0.9870439223284632, 0.995069703146784] | 0.9115 | 0.3519 | True |
| rare_binary | snapshot_ate | 1.000 [0.9980829527187471, 1.0] | 0.8775 | 0.3839 | True |
| rare_binary | effect_difference | 0.970 [0.9615758302685606, 0.9766221452870616] | 0.9565 | 0.4718 | False |
| rare_binary | cost_difference | 0.955 [0.9444626753715428, 0.9627947286497984] | n/a | 0.0177 | True |
| rare_binary | cost_ratio | 0.949 [0.9379251286390553, 0.957355279949661] | n/a | 0.0080 | True |
| borderline_sparse | full_ate | 0.940 [0.9281849047504189, 0.9491300106893599] | 0.9515 | 0.0351 | False |
| borderline_sparse | snapshot_ate | 0.939 [0.9271069197684702, 0.9482118297658712] | 0.9495 | 0.0498 | False |
| borderline_sparse | effect_difference | 0.940 [0.9281849047504189, 0.9491300106893599] | 0.9475 | 0.0431 | False |
| borderline_sparse | cost_difference | 0.950 [0.9390120477558319, 0.9582645267383219] | n/a | 0.0177 | True |
| borderline_sparse | cost_ratio | 0.960 [0.9504930634412286, 0.9677432530600186] | n/a | 0.0080 | True |
| near_zero_variance | full_ate | 1.000 [0.9980829527187471, 1.0] | 1.0 | 0.7683 | True |
| near_zero_variance | snapshot_ate | 1.000 [0.9980829527187471, 1.0] | 1.0 | 0.7683 | True |
| near_zero_variance | effect_difference | 1.000 [0.9980829527187471, 1.0] | 1.0 | 1.5365 | True |
| near_zero_variance | cost_difference | 0.946 [0.9346702670259672, 0.9546216438464366] | n/a | 0.0360 | True |
| near_zero_variance | cost_ratio | 0.950 [0.9395558910656043, 0.958718766381268] | n/a | 0.0162 | True |
| pre_boundary_failure | full_ate | 0.948 [0.9368392097083903, 0.9564450329748885] | 0.942 | 0.1095 | True |
| pre_boundary_failure | snapshot_ate | 0.949 [0.9384684614587506, 0.9578100300826842] | 0.9505 | 0.0962 | True |
| pre_boundary_failure | cost_difference | 0.949 [0.9384684614587506, 0.9578100300826842] | n/a | 0.0177 | True |
| pre_boundary_failure | cost_ratio | 0.941 [0.9298033851481022, 0.9505057791498326] | n/a | 0.0080 | False |
| differential_runtime_failure | full_ate | 0.944 [0.9330459959530122, 0.9532516660612351] | 0.944 | 0.1092 | True |
| differential_runtime_failure | snapshot_ate | 0.953 [0.9422790928066448, 0.9609859794038215] | 0.9445 | 0.0725 | True |
| differential_runtime_failure | effect_difference | 0.940 [0.9287241955068142, 0.9495888028856831] | 0.9385 | 0.1312 | False |
| differential_runtime_failure | cost_difference | 0.951 [0.9400999950103996, 0.9591727453891916] | n/a | 0.0177 | True |
| differential_runtime_failure | cost_ratio | 0.941 [0.9298033851481022, 0.9505057791498326] | n/a | 0.0080 | False |
| known_method_difference | full_ate | 0.948 [0.9368392097083903, 0.9564450329748885] | 0.9475 | 0.0684 | True |
| known_method_difference | snapshot_ate | 0.949 [0.9379251286390553, 0.957355279949661] | 0.946 | 0.0497 | True |
| known_method_difference | effect_difference | 0.946 [0.9346702670259672, 0.9546216438464366] | 0.951 | 0.0846 | True |
| known_method_difference | cost_difference | 0.950 [0.9395558910656043, 0.958718766381268] | n/a | 0.0112 | True |
| known_method_difference | cost_ratio | 0.943 [0.9319642649870397, 0.9523372311217702] | n/a | 0.0050 | True |
| cost_null | full_ate | 0.942 [0.9303432888168627, 0.9509639584337911] | 0.9415 | 0.1091 | True |
| cost_null | snapshot_ate | 0.955 [0.9450093040187734, 0.9632461829552864] | 0.9555 | 0.0678 | True |
| cost_null | effect_difference | 0.949 [0.9379251286390553, 0.957355279949661] | 0.9505 | 0.1286 | True |
| cost_null | cost_difference | 0.954 [0.9439163444279337, 0.9623429766406886] | n/a | 0.0080 | True |
| cost_null | cost_ratio | 0.955 [0.9450093040187734, 0.9632461829552864] | n/a | 0.0080 | True |

Failed cells: null_n50, null_n200, high_prefix_correlation, unequal_prefix_counts, one_repetition, five_repetitions, rare_binary, borderline_sparse, pre_boundary_failure, differential_runtime_failure

Any failed applicable validation cell blocks confirmatory effect inference. Debug results cannot unlock paid confirmation. Raw per-replicate records retain oracles, failures and intervals.
