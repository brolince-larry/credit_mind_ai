import polars as pl

from creditmind.data.validation.quality import (
    anomaly_report,
    duplicate_report,
    missing_value_report,
    target_distribution,
)


def test_missing_values_above_threshold_are_listed():
    df = pl.DataFrame({"a": [1, None, None, 4], "b": [1, 2, 3, 4]})
    report = missing_value_report(df)
    assert [c["column"] for c in report["high_missing_columns"]] == ["a"]


def test_duplicate_ids_are_counted():
    assert duplicate_report(pl.DataFrame({"SK_ID_CURR": [1, 1, 2]}))["duplicate_count"] == 1


def test_target_distribution():
    dist = target_distribution(pl.DataFrame({"TARGET": [0, 0, 0, 1]}))
    assert dist[1] == {"count": 1, "pct": 0.25}


def test_anomalies(raw_applications):
    report = anomaly_report(raw_applications)
    assert report["unemployed_placeholder"] == 1
    assert report["income_outliers_over_10m"] == 1
