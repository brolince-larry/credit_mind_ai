"""Save the feature schema for the trained model and prove it matches."""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import joblib
import numpy as np
import polars as pl

from creditmind.models.default_prediction.baseline import prepare_xy
from creditmind.models.default_prediction.schema import FeatureSchema


def main():
    df = pl.read_parquet(PROJECT_ROOT / "data" / "processed" / "application_train_features.parquet")
    model = joblib.load(PROJECT_ROOT / "models" / "baseline_lgbm.pkl")

    schema = FeatureSchema.fit(df)
    if schema.columns != list(model.feature_name_):
        raise SystemExit("Schema does not match the trained model; not saved.")

    sample = df.sample(n=1000, seed=42)
    expected = model.predict_proba(prepare_xy(df)[0])[:, 1]
    full = model.predict_proba(schema.transform(df))[:, 1]
    if not np.allclose(full, expected, rtol=0, atol=1e-12):
        raise SystemExit("Predictions differ from training preparation; not saved.")

    singles = [model.predict_proba(schema.transform(sample.slice(i, 1)))[0, 1] for i in range(100)]
    batch = model.predict_proba(schema.transform(sample.head(100)))[:, 1]
    if not np.allclose(singles, batch, rtol=0, atol=1e-12):
        raise SystemExit("Single-row predictions differ from batch; not saved.")

    out = PROJECT_ROOT / "models" / "feature_schema.json"
    schema.save(out)
    print(f"Columns: {len(schema.columns)} (model expects {len(model.feature_name_)})")
    print(f"Predictions identical on all {df.height:,} rows; 100 single rows match batch.")
    print(f"Saved -> {out.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
