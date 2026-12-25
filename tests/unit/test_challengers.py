import numpy as np
import pandas as pd
import pytest

from creditmind.models.challengers.scorecard import Scorecard
from creditmind.models.default_prediction.baseline import fit_lgbm
from creditmind.models.default_prediction.monotonic import DIRECTIONS, constraints_for
from creditmind.models.default_prediction.schema import FeatureSchema
from creditmind.models.evaluation.bootstrap import auc_intervals


def applicants(n=4000, seed=0):
    rng = np.random.default_rng(seed)
    score, noise = rng.random(n), rng.random(n)
    job = rng.choice(["office", "driver"], n)
    risk = 0.4 - 0.35 * score + 0.1 * (job == "driver")
    X = pd.DataFrame({"EXT_SOURCE_1": np.where(rng.random(n) < 0.1, np.nan, score), "noise": noise, "job": job})
    return X, (rng.random(n) < risk).astype(int)


def test_constraints_line_up_with_model_columns():
    schema = FeatureSchema({"job": ["a", "b", None], "EXT_SOURCE_2": None, "AGE_YEARS": None})
    assert constraints_for(schema) == [0, 0, 0, -1, 0]
    assert "AGE_YEARS" not in DIRECTIONS and "DAYS_BIRTH" not in DIRECTIONS


def test_a_constrained_model_never_scores_a_better_applicant_as_riskier():
    X, y = applicants()
    X = X[["EXT_SOURCE_1", "noise"]]
    model = fit_lgbm(X.iloc[:3000], y[:3000], X.iloc[3000:], y[3000:], monotone_constraints=[-1, 0])
    sweep = pd.DataFrame({"EXT_SOURCE_1": np.linspace(0, 1, 200), "noise": 0.5})
    assert np.all(np.diff(model.predict_proba(sweep)[:, 1]) <= 1e-12)


def test_scorecard_learns_the_direction_and_shows_its_points():
    X, y = applicants()
    card = Scorecard.fit(X, y)
    assert "EXT_SOURCE_1" in card.features
    assert all(weight <= 0 for weight in card.coefficients.values())
    low, high = card.predict(pd.DataFrame({"EXT_SOURCE_1": [0.05, 0.95], "noise": [0.5, 0.5],
                                           "job": ["office", "office"]}))
    assert low > high
    points = card.points()
    score = points[points.input == "EXT_SOURCE_1"]
    assert {"(missing)"} < set(score.band)
    by_band = score[score.band != "(missing)"].points.tolist()
    assert by_band[0] < by_band[-1]  # higher score, more points


def test_scorecard_copes_with_unseen_and_missing_values():
    X, y = applicants()
    card = Scorecard.fit(X, y)
    odd = pd.DataFrame({"EXT_SOURCE_1": [np.nan], "noise": [np.nan], "job": ["astronaut"]})
    assert 0 < card.predict(odd)[0] < 1


def test_intervals_are_paired_against_the_baseline():
    X, y = applicants()
    good = 0.4 - 0.35 * X["EXT_SOURCE_1"].fillna(0.5).to_numpy()
    random = np.random.default_rng(1).random(len(y))
    rows = {r["model"]: r for r in auc_intervals(y, {"good": good, "random": random}, "good", samples=200)}
    assert rows["good"]["low"] < rows["good"]["auc"] < rows["good"]["high"]
    assert rows["good"]["difference_low"] == rows["good"]["difference_high"] == 0
    assert rows["random"]["difference_high"] < 0
