import numpy as np


def assignments(design: str, repetitions: int, seed: int) -> list[tuple[int, str, int]]:
    if repetitions < 2:
        raise ValueError("At least two repetitions required")
    rng = np.random.default_rng(seed)
    result = []
    if design == "paired":
        for index in range(repetitions):
            pair_seed = int(rng.integers(2**31))
            for arm in rng.permutation(["control", "treatment"]):
                result.append((index, str(arm), pair_seed))
    elif design == "independent":
        arms = rng.permutation(["control"] * repetitions + ["treatment"] * repetitions)
        for index, arm in enumerate(arms):
            result.append((index, str(arm), int(rng.integers(2**31))))
    else:
        raise ValueError("Unknown experimental design")
    return result
