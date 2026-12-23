import pytest

from creditmind.features.engineering import NEW_FEATURES, build_features


def test_adds_every_declared_feature(raw_applications):
    df, added = build_features(raw_applications)
    assert added == NEW_FEATURES
    assert set(NEW_FEATURES) <= set(df.columns)


def test_ratios_and_age(raw_applications):
    row = build_features(raw_applications)[0].row(0, named=True)
    assert row["CREDIT_TO_INCOME_RATIO"] == pytest.approx(5.0)
    assert row["ANNUITY_TO_INCOME_RATIO"] == pytest.approx(0.25)
    assert row["INCOME_PER_FAMILY_MEMBER"] == pytest.approx(50_000)
    assert row["AGE_YEARS"] == pytest.approx(40.0)


def test_zero_denominator_gives_null_not_infinity(raw_applications):
    df, _ = build_features(raw_applications)
    assert df["CREDIT_TO_GOODS_RATIO"][2] is None


def test_behaviour_flags(raw_applications):
    df, _ = build_features(raw_applications)
    assert df["IS_WEEKEND_APPLICATION"].to_list() == [0, 1, 1, 0]
    assert df["DOCUMENTS_PROVIDED_COUNT"].to_list() == [1, 0, 0, 0]
