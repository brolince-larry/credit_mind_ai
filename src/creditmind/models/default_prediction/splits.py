"""Four-way split so that no data set is used for two jobs."""
import numpy as np
from sklearn.model_selection import train_test_split

SHARES = {"train": 0.60, "stop": 0.10, "calibration": 0.15, "test": 0.15}


def four_way_split(y, random_state=42) -> dict[str, np.ndarray]:
    remaining = np.arange(len(y))
    parts = {}
    for name in ["test", "calibration", "stop"]:
        remaining, parts[name] = train_test_split(
            remaining,
            test_size=round(SHARES[name] * len(y)),
            random_state=random_state,
            stratify=y[remaining],
        )
    parts["train"] = remaining
    return parts
