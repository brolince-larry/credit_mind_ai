"""How much could a test result change by luck of the sample?"""
import numpy as np
from sklearn.metrics import roc_auc_score


def auc_intervals(y, predictions: dict[str, np.ndarray], baseline: str,
                  samples: int = 1000, level: float = 0.95, seed: int = 42) -> list[dict]:
    """AUC with an interval for each model, and for its difference from the baseline.

    Every model is measured on the same resampled applicants, so the differences
    are paired and much more precise than comparing two separate intervals.
    """
    y = np.asarray(y)
    rng = np.random.default_rng(seed)
    scores = {name: [] for name in predictions}
    for _ in range(samples):
        take = rng.integers(0, len(y), len(y))
        for name, probability in predictions.items():
            scores[name].append(roc_auc_score(y[take], probability[take]))
    scores = {name: np.array(values) for name, values in scores.items()}
    ends = [(1 - level) / 2, 1 - (1 - level) / 2]

    rows = []
    for name, probability in predictions.items():
        low, high = np.quantile(scores[name], ends)
        difference_low, difference_high = np.quantile(scores[name] - scores[baseline], ends)
        rows.append({"model": name, "auc": float(roc_auc_score(y, probability)),
                     "low": float(low), "high": float(high),
                     "difference_low": float(difference_low), "difference_high": float(difference_high)})
    return rows
