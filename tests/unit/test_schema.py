import polars as pl
import pytest

from creditmind.models.default_prediction.baseline import prepare_xy
from creditmind.models.default_prediction.schema import FeatureSchema


@pytest.fixture
def training() -> pl.DataFrame:
    return pl.DataFrame({
        "SK_ID_CURR": [1, 2, 3],
        "TARGET": [0, 1, 0],
        "CODE_GENDER": ["F", "M", "F"],
        "AMT CREDIT": [10, 20, 30],
        "HOUSE": ["flat", None, "block"],
    })


def test_matches_training_preparation_exactly(training):
    X_train, _ = prepare_xy(training)
    X = FeatureSchema.fit(training).transform(training)
    assert list(X.columns) == list(X_train.columns)
    assert (X.to_numpy() == X_train.to_numpy().astype(float)).all()


def test_single_applicant_gets_every_training_column(training):
    schema = FeatureSchema.fit(training)
    one = training.slice(1, 1).drop("TARGET")
    # the old approach loses columns for a single row
    assert prepare_xy(training.slice(1, 1))[0].shape[1] < len(schema.columns)
    assert schema.transform(one).equals(schema.transform(training).iloc[[1]].reset_index(drop=True))


def test_unseen_category_is_reported_not_invented(training):
    schema = FeatureSchema.fit(training)
    row = training.slice(0, 1).with_columns(pl.lit("castle").alias("HOUSE"))
    assert schema.unknown_categories(row) == {"HOUSE": ["castle"]}
    assert schema.transform(row).filter(like="HOUSE").to_numpy().sum() == 0


def test_missing_input_column_is_an_error(training):
    with pytest.raises(ValueError, match="AMT CREDIT"):
        FeatureSchema.fit(training).transform(training.drop("AMT CREDIT"))


def test_survives_save_and_load(training, tmp_path):
    schema = FeatureSchema.fit(training)
    schema.save(tmp_path / "s.json")
    assert FeatureSchema.load(tmp_path / "s.json") == schema
