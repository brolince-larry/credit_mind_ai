"""Turn raw model scores into probabilities that match observed default rates."""
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss
from sklearn.model_selection import StratifiedKFold

METHODS = ("sigmoid", "isotonic")


def _logit(p):
    p = np.clip(p, 1e-7, 1 - 1e-7)
    return np.log(p / (1 - p))


@dataclass(frozen=True)
class Calibrator:
    method: str
    params: dict

    @classmethod
    def fit(cls, raw, y, method: str) -> "Calibrator":
        raw, y = np.asarray(raw, float), np.asarray(y)
        if method == "sigmoid":
            lr = LogisticRegression(alpha=1e-6).fit(_logit(raw).reshape(-1, 1), y)
            return cls(method, {"slope": float(lr.coef_[0, 0]), "intercept": float(lr.intercept_[0])})
        if method == "isotonic":
            iso = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip").fit(raw, y)
            return cls(method, {"x": iso.X_thresholds_.tolist(), "y": iso.y_thresholds_.tolist()})
        raise ValueError(f"Unknown calibration method: {method}")

    def predict(self, raw) -> np.ndarray:
        raw = np.asarray(raw, float)
        if self.method == "sigmoid":
            z = self.params["slope"] * _logit(raw) + self.params["intercept"]
            return 1 / (1 + np.exp(-z))
        return np.interp(raw, self.params["x"], self.params["y"])

    def save(self, path: Path) -> None:
        Path(path).write_text(
            json.dumps({"method": self.method, "params": self.params}), encoding="utf-8"
        )

    @classmethod
    def load(cls, path: Path) -> "Calibrator":
        return cls(**json.loads(Path(path).read_text(encoding="utf-8")))


def choose_method(raw, y, folds=5, random_state=42) -> tuple[str, dict[str, float]]:
    """Pick the method with the lowest cross-validated Brier score."""
    raw, y = np.asarray(raw, float), np.asarray(y)
    splitter = StratifiedKFold(folds, shuffle=True, random_state=random_state)
    scores = {}
    for method in METHODS:
        held_out = np.empty(len(y))
        for fit_idx, eval_idx in splitter.split(raw, y):
            calibrator = Calibrator.fit(raw[fit_idx], y[fit_idx], method)
            held_out[eval_idx] = calibrator.predict(raw[eval_idx])
        scores[method] = float(brier_score_loss(y, held_out))
    return min(scores, key=scores.get), scores
