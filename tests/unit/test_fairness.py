import polars as pl
import pytest

from creditmind.governance.fairness import group_metrics, top_share
from creditmind.models.default_prediction.schema import PROTECTED_COLUMNS, SOCIAL_CIRCLE_COLUMNS, FeatureSchema


def test_top_share_flags_highest_scores_even_with_ties():
    assert top_share([0.1, 0.9, 0.5, 0.5], 0.5).tolist() == [False, True, True, False]


def test_error_rates_per_group():
    table = group_metrics(y=[0, 0, 1, 1], flagged=[1, 0, 1, 0], groups=["a"] * 4, min_size=1)
    assert table.loc[0, "false_positive_rate"] == 0.5
    assert table.loc[0, "false_negative_rate"] == 0.5


def test_tiny_groups_are_left_out():
    table = group_metrics([0, 1, 0], [0, 1, 0], ["a", "a", "b"], min_size=2)
    assert table["group"].tolist() == ["a"]


@pytest.mark.parametrize("column", ["CODE_GENDER", "DAYS_BIRTH", "AGE_YEARS", "EMPLOYMENT_TO_AGE_RATIO"])
def test_excluded_attributes_never_reach_the_model(column):
    df = pl.DataFrame({c: [1, 2] for c in PROTECTED_COLUMNS + ["AMT_CREDIT"]})
    schema = FeatureSchema.fit(df.drop(PROTECTED_COLUMNS))
    assert column not in schema.sources
    assert schema.transform(df).shape[1] == 1


def test_social_circle_columns_are_all_four():
    assert sorted(SOCIAL_CIRCLE_COLUMNS) == [
        "DEF_30_CNT_SOCIAL_CIRCLE", "DEF_60_CNT_SOCIAL_CIRCLE",
        "OBS_30_CNT_SOCIAL_CIRCLE", "OBS_60_CNT_SOCIAL_CIRCLE",
    ]
