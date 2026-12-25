"""A traditional points scorecard: a few inputs, each cut into bands.

Each band gets a weight of evidence (how much safer or riskier than average it
was in training) and a logistic regression adds them up. Every score can be
worked out by hand, which makes it the yardstick for the complex model.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

MISSING, OTHER = "(missing)", "(other)"
# points added to a score doubles the odds of repayment; common convention
BASE_POINTS, DOUBLE_ODDS = 600, 20


def _bands(values: pd.Series, spec: dict) -> pd.Series:
    if spec["kind"] == "number":
        labels = np.searchsorted(spec["edges"], values.to_numpy(dtype=float), side="right").astype(str)
        return pd.Series(np.where(values.isna(), MISSING, labels), index=values.index)
    known = values.where(values.isin(spec["categories"]), OTHER)
    return known.where(values.notna(), MISSING)


def _fit_bands(values: pd.Series, y: np.ndarray, bins: int) -> tuple[dict, float]:
    if pd.api.types.is_numeric_dtype(values):
        present = values.dropna().to_numpy(dtype=float)
        quantiles = np.quantile(present, np.linspace(0, 1, bins + 1)[1:-1]) if len(present) else []
        spec = {"kind": "number", "edges": np.unique(quantiles).tolist()}
    else:
        common = values.value_counts(normalize=True)
        spec = {"kind": "text", "categories": sorted(common[common >= 0.02].index)}
    counts = pd.crosstab(_bands(values, spec), y).reindex(columns=[0, 1], fill_value=0) + 0.5
    good, bad = counts[0] / counts[0].sum(), counts[1] / counts[1].sum()
    woe = np.log(good / bad)
    spec["woe"] = woe.to_dict()
    return spec, float(((good - bad) * woe).sum())  # information value


@dataclass
class Scorecard:
    features: dict[str, dict]
    coefficients: dict[str, float]
    intercept: float

    @classmethod
    def fit(cls, X: pd.DataFrame, y, max_features: int = 20, bins: int = 8,
            max_correlation: float = 0.7) -> "Scorecard":
        y = np.asarray(y)
        fitted = {name: _fit_bands(X[name], y, bins) for name in X.columns}
        woe = pd.DataFrame({name: _bands(X[name], spec).map(spec["woe"]).fillna(0)
                            for name, (spec, _) in fitted.items()})
        chosen: list[str] = []
        for name in sorted(fitted, key=lambda n: fitted[n][1], reverse=True):
            # skip inputs that mostly repeat one already chosen
            if len(chosen) < max_features and fitted[name][1] > 0 and all(
                    abs(woe[name].corr(woe[other])) < max_correlation for other in chosen):
                chosen.append(name)
        while True:
            model = LogisticRegression(max_iter=1000).fit(woe[chosen], y)
            weights = dict(zip(chosen, model.coef_[0]))
            # a safer band must never add risk; drop inputs where the sum turns it round
            wrong_way = [name for name, weight in weights.items() if weight > 0]
            if not wrong_way:
                break
            chosen = [name for name in chosen if name not in wrong_way]
        return cls({name: fitted[name][0] for name in chosen},
                   {name: float(weights[name]) for name in chosen}, float(model.intercept_[0]))

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        total = np.full(len(X), self.intercept)
        for name, spec in self.features.items():
            total += self.coefficients[name] * _bands(X[name], spec).map(spec["woe"]).fillna(0).to_numpy()
        return 1 / (1 + np.exp(-total))

    def points(self) -> pd.DataFrame:
        """The card itself: points for each band of each input. Higher is safer."""
        factor = DOUBLE_ODDS / np.log(2)
        share = (BASE_POINTS - factor * self.intercept) / len(self.features)
        rows = []
        for name, spec in self.features.items():
            for band, woe in spec["woe"].items():
                label = band
                if spec["kind"] == "number" and band != MISSING:
                    edges, i = spec["edges"], int(band)
                    low = f"{edges[i - 1]:g}" if i > 0 else "lowest"
                    high = f"{edges[i]:g}" if i < len(edges) else "highest"
                    label = f"{low} to {high}"
                rows.append({"input": name, "band": label,
                             "points": round(share - factor * self.coefficients[name] * woe)})
        return pd.DataFrame(rows)
