"""Post-hoc diagnostic of coverage-only MC gates; never changes study gates."""

import json
from pathlib import Path

from scipy.stats import binom

from causal_eval.confirmation.calibration import wilson

rows = []
for n in [2000, 5000, 10000, 20000]:
    lo, hi = 0, n
    while lo < hi:
        middle = (lo + hi) // 2
        if wilson(middle, n)[0] >= 0.93:
            hi = middle
        else:
            lo = middle + 1
    rows.append(
        {
            "simulations_per_metric": n,
            "required_covered": lo,
            "coverage_only_failure_probability": {
                str(p): float(binom.cdf(lo - 1, n, p)) for p in [0.93, 0.94, 0.95, 0.96]
            },
            "family84_union_bound_at_exact95": min(1.0, 84 * float(binom.cdf(lo - 1, n, 0.95))),
        }
    )
Path("docs/calibration-v3/gate-operating-diagnostic.json").write_text(
    json.dumps(
        {
            "posthoc": True,
            "changes_gate": False,
            "assumes_iid_replicates": True,
            "family_size": 84,
            "caveat": "Coverage-only calculations omit bias and availability gates; union bound needs no cross-metric independence. Not a new protocol or estimator guarantee.",
            "rows": rows,
        },
        indent=2,
    )
)
