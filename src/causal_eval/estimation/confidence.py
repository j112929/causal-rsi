from typing import Any

import numpy as np


def bootstrap_effect(
    control: Any,
    treatment: Any,
    paired: bool,
    clusters: Any = None,
    treatment_clusters: Any = None,
    samples: int = 2000,
    confidence: float = 0.95,
    seed: int = 0,
) -> tuple[float, float, float]:
    if samples < 100 or not 0 < confidence < 1:
        raise ValueError("Need >=100 bootstrap draws and confidence in (0,1)")
    c, t = np.asarray(control, dtype=float), np.asarray(treatment, dtype=float)
    rng = np.random.default_rng(seed)

    def means(values: Any, labels: Any) -> Any:
        if labels is None:
            return values[rng.integers(len(values), size=(samples, len(values)))].mean(axis=1)
        labels = np.asarray(labels)
        unique = np.unique(labels)
        totals = np.array([values[labels == group].sum() for group in unique])
        counts = np.array([(labels == group).sum() for group in unique])
        draws = rng.integers(len(unique), size=(samples, len(unique)))
        return totals[draws].sum(axis=1) / counts[draws].sum(axis=1)

    if paired:
        effects = means(t - c, clusters)
    elif clusters is not None and treatment_clusters is not None:
        # Shared task clusters are resampled jointly, preserving within-task covariance.
        cl, tl = np.asarray(clusters), np.asarray(treatment_clusters)
        unique = np.unique(np.concatenate([cl, tl]))
        cs = np.array([c[cl == group].sum() for group in unique])
        ts = np.array([t[tl == group].sum() for group in unique])
        cn = np.array([(cl == group).sum() for group in unique])
        tn = np.array([(tl == group).sum() for group in unique])
        effects_list = []
        for _ in range(samples):
            for attempt in range(100):
                draw = rng.integers(len(unique), size=len(unique))
                if cn[draw].sum() and tn[draw].sum():
                    effects_list.append(
                        float(ts[draw].sum()) / float(tn[draw].sum())
                        - float(cs[draw].sum()) / float(cn[draw].sum())
                    )
                    break
            else:
                raise ValueError("Insufficient arm overlap for cluster bootstrap")
        effects = np.asarray(effects_list)
    else:
        effects = means(t, treatment_clusters) - means(c, clusters)
    alpha = (1 - confidence) / 2
    lower, upper = np.quantile(effects, [alpha, 1 - alpha])
    return float(effects.std(ddof=1)), float(lower), float(upper)
