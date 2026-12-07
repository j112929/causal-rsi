import numpy as np

from causal_eval.estimation.ate import estimate_ate


def synthetic_benchmark(
    simulations: int = 100,
    tasks: int = 60,
    repetitions: int = 3,
    seed: int = 42,
    bootstrap_samples: int = 500,
) -> dict:
    """Known SCM: D -> retrieval quality -> Y; D -> Y; randomized strategy -> quality.

    Task-specific effects yield heterogeneity, mediator is retrieval quality.
    Confounded observational contrast is reported separately from randomized effects.
    """
    if simulations < 2 or tasks < 20 or repetitions < 1:
        raise ValueError("Need >=2 simulations, >=20 tasks and >=1 repetition")
    rng = np.random.default_rng(seed)
    results = {}
    for scenario, coefficient in [("positive", 0.3), ("negative", -0.3), ("zero", 0.0)]:
        errors, covered, rejected, observational = [], [], [], []
        for _ in range(simulations):
            difficulty = rng.uniform(size=tasks)
            d = np.repeat(difficulty, repetitions)
            clusters = np.repeat(np.arange(tasks), repetitions).tolist()
            # Binary effect modifier has population expectation zero.
            modifier = np.repeat(np.where(rng.random(tasks) < 0.5, -0.1, 0.1), repetitions)
            mediator_control, mediator_treatment = 0.3 - 0.1 * d, 1.0 - 0.1 * d
            shared = rng.normal(0, 0.15, len(d))
            control = 0.6 - 0.3 * d + (coefficient + modifier) * mediator_control + shared
            treatment = (
                0.6
                - 0.3 * d
                + (coefficient + modifier) * mediator_treatment
                + shared
                + rng.normal(0, 0.1, len(d))
            )
            truth = coefficient * 0.7
            estimate = estimate_ate(
                control,
                treatment,
                clusters=clusters,
                bootstrap_samples=bootstrap_samples,
                seed=int(rng.integers(2**31)),
            )
            errors.append(estimate.effect - truth)
            covered.append(estimate.ci_lower <= truth <= estimate.ci_upper)
            rejected.append(not estimate.ci_lower <= 0 <= estimate.ci_upper)
            assigned = rng.random(len(d)) < (0.1 + 0.8 * d)
            observed = np.where(assigned, treatment, control)
            observational.append(float(observed[assigned].mean() - observed[~assigned].mean()))
        results[scenario] = {
            "ground_truth_ate": coefficient * 0.7,
            "bias": float(np.mean(errors)),
            "rmse": float(np.sqrt(np.mean(np.square(errors)))),
            "coverage": float(np.mean(covered)),
            "rejection_rate": float(np.mean(rejected)),
            "power": float(np.mean(rejected)) if coefficient else None,
            "false_positive_rate": float(np.mean(rejected)) if coefficient == 0 else None,
            "confounded_observational_contrast": float(np.mean(observational)),
            "simulations": simulations,
            "tasks": tasks,
            "repetitions_per_task": repetitions,
        }
    return {
        "seed": seed,
        "scenarios": results,
        "assumptions": [
            "Independent sampled task clusters",
            "Randomized intervention; mediator evolves naturally",
            "No interference",
        ],
        "limitations": [
            "Finite Monte Carlo error; coverage is empirical, not guaranteed",
            "Synthetic outcomes do not establish performance on real agents",
        ],
    }
