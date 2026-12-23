import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import joblib
import polars as pl

from creditmind.models.default_prediction.baseline import train_baseline
from creditmind.models.default_prediction.schema import FeatureSchema


def main():
    print("================================")
    print("      BASELINE MODEL TRAINING")
    print("================================")

    data_path = (
        PROJECT_ROOT / "data" / "processed"
        / "application_train_features.parquet"
    )

    df = pl.read_parquet(data_path)

    print(f"\nDataset: {df.height:,} rows x {df.width} columns")
    print("\nTraining LightGBM...")

    model, metrics = train_baseline(df)

    print("\n--- VALIDATION RESULTS ---")
    print(f"AUC:           {metrics['valid_auc']:.4f}")
    print(f"KS:            {metrics['valid_ks']:.4f}")
    print(f"Features:      {metrics['n_features']}")
    print(f"Training rows: {metrics['n_train']:,}")
    print(f"Validation:    {metrics['n_valid']:,}")
    print(f"Best iteration:{metrics['best_iteration']}")

    output_dir = PROJECT_ROOT / "models"
    output_dir.mkdir(exist_ok=True)

    output_path = output_dir / "baseline_lgbm.pkl"
    joblib.dump(model, output_path)
    FeatureSchema.fit(df).save(output_dir / "feature_schema.json")

    print(f"\nModel saved -> {output_path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
