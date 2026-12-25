import numpy as np
import polars as pl
import pytest

from creditmind.explainability.factors import top_factors
from creditmind.models.default_prediction.schema import FeatureSchema


class StubModel:
    """Contributions in schema order, then the baseline."""

    def predict(self, X, pred_contrib):
        return np.array([[0.5, 0.2, -0.1, -0.4, -0.3, 9.9]])


@pytest.fixture
def result():
    features = pl.DataFrame({
        "EXT_SOURCE_1": [0.4], "EXT_SOURCE_1_MISSING": [1],
        "HOUSE": ["flat"], "ANNUITY_TO_INCOME_RATIO": [0.2],
    })
    schema = FeatureSchema({
        "EXT_SOURCE_1": None, "EXT_SOURCE_1_MISSING": None,
        "HOUSE": ["block", "flat"], "ANNUITY_TO_INCOME_RATIO": None,
    })
    supplied = {"EXT_SOURCE_1": None, "HOUSE": "flat", "AMT_ANNUITY": None, "AMT_INCOME_TOTAL": 1.0}
    return top_factors(StubModel(), schema, schema.transform(features), features, supplied)


def test_encoded_columns_are_summed_into_one_factor(result):
    score = result["increases_risk"][0]
    assert score["feature"] == "EXT_SOURCE_1"
    assert score["contribution"] == pytest.approx(0.7)
    assert [f["feature"] for f in result["reduces_risk"]] == ["HOUSE", "ANNUITY_TO_INCOME_RATIO"]
    assert result["reduces_risk"][0]["contribution"] == pytest.approx(-0.5)


def test_filled_in_values_are_never_shown_as_supplied(result):
    assert result["increases_risk"][0]["value"] is None          # score not given
    assert result["reduces_risk"][1]["value"] is None            # instalment not given
    assert result["reduces_risk"][0]["value"] == "flat"


def test_days_and_years_are_one_factor_and_unemployed_has_no_job_length():
    features = pl.DataFrame({"DAYS_EMPLOYED": [-700.0], "YEARS_EMPLOYED": [1.9]})
    schema = FeatureSchema({"DAYS_EMPLOYED": None, "YEARS_EMPLOYED": None})

    class TwoColumns:
        def predict(self, X, pred_contrib):
            return np.array([[0.1, 0.2, 0.0]])

    result = top_factors(TwoColumns(), schema, schema.transform(features), features,
                         {"DAYS_EMPLOYED": 365_243})
    [factor] = result["increases_risk"]
    assert factor["feature"] == "YEARS_EMPLOYED"
    assert factor["contribution"] == pytest.approx(0.3)
    assert factor["value"] is None
