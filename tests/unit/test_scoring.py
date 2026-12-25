import numpy as np
import pytest

from creditmind.data.transformation.cleaner import apply_cleaning, clean_application, fit_medians
from creditmind.features.engineering import build_features
from creditmind.models.calibration.calibrator import Calibrator
from creditmind.models.default_prediction.schema import FeatureSchema
from creditmind.scoring.service import ScoringService


class StubModel:
    """Returns a fixed probability, so no trained model is needed."""

    def predict_proba(self, X):
        self.seen = X
        return np.tile([0.75, 0.25], (len(X), 1))


@pytest.fixture
def service(raw_applications):
    features, _ = build_features(clean_application(raw_applications)[0])
    return ScoringService(StubModel(), FeatureSchema.fit(features), fit_medians(raw_applications))


def test_one_row_uses_training_medians(raw_applications):
    medians = fit_medians(raw_applications)
    one = apply_cleaning(raw_applications.slice(1, 1), medians)
    assert one["DAYS_EMPLOYED"][0] == -2191
    assert one["AMT_ANNUITY"][0] == medians["AMT_ANNUITY"]


def test_scores_a_raw_application(service, raw_applications):
    result = service.score(raw_applications.row(1, named=True))
    assert result == {"probability_of_default": 0.25, "calibrated": False, "warnings": []}
    assert list(service.model.seen.columns) == service.schema.columns


def test_unseen_value_produces_a_warning(service, raw_applications):
    application = raw_applications.row(0, named=True) | {"CODE_GENDER": "Q"}
    assert service.score(application)["warnings"] == ["Unrecognised value for CODE_GENDER: Q"]


@pytest.mark.parametrize("income", [None, 20_000_000.0])
def test_untrustworthy_income_is_refused(service, raw_applications, income):
    application = raw_applications.row(0, named=True) | {"AMT_INCOME_TOTAL": income}
    with pytest.raises(ValueError, match="manual review"):
        service.score(application)


def test_calibrator_is_applied_and_declared(service, raw_applications):
    service.calibrator = Calibrator("isotonic", {"x": [0.0, 1.0], "y": [0.0, 0.5]})
    result = service.score(raw_applications.row(0, named=True))
    assert result["probability_of_default"] == pytest.approx(0.125)
    assert result["calibrated"] is True


def test_batch_scoring_matches_scoring_one_at_a_time(service, raw_applications):
    batch = raw_applications.head(3)  # the fourth has an implausible income
    one_at_a_time = [service.score(row)["probability_of_default"] for row in batch.iter_rows(named=True)]
    assert list(service.score_many(batch)) == pytest.approx(one_at_a_time)
