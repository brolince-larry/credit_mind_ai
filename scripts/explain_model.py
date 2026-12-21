import sys
from pathlib import Path
import shap
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import joblib
import polars as pl

from creditmind.explainability.shap_explainer import (
    CreditRiskExplainer
)


def main():

    print("================================")
    print("   CREDITMIND SHAP EXPLAINABILITY")
    print("================================")

    # Load the processed dataset
    data_path = (
        PROJECT_ROOT / "data" / "processed"
        / "application_train_features.parquet"
    )

    df = pl.read_parquet(data_path)

    # Load the trained model
    model_path = PROJECT_ROOT / "models" / "baseline_lgbm.pkl"
    model = joblib.load(model_path)

    # Prepare model inputs
    from creditmind.models.default_prediction.baseline import prepare_xy

    X, y = prepare_xy(df)

    # Use a sample to reduce memory usage
    X_sample = X.sample(n=1000, random_state=42)

    print(f"\nAnalysing {len(X_sample):,} applications...")

    # Initialize explainer
    explainer = CreditRiskExplainer(
        model=model,
        feature_names=list(X.columns)
    )

    # Calculate feature importance
    importance = explainer.get_feature_importance(X_sample)
    # Calculate SHAP values for the sample
    shap_values = explainer.calculate_shap_values(X_sample)

# Handle binary classification output
    if isinstance(shap_values, list):
     shap_values = shap_values[-1]

# Generate SHAP summary plot
    shap.summary_plot(
     shap_values,
     X_sample,
     max_display=20,
     show=False
)

    plt.title("CreditMind AI - SHAP Feature Impact")
    plt.tight_layout()



    print("\nTOP 20 IMPORTANT FEATURES")
    print(importance.head(20).to_string(index=False))

    # Save results
    output_dir = PROJECT_ROOT / "artifacts"
    output_dir.mkdir(exist_ok=True)
    # Save visualization
    plot_path = output_dir / "shap_summary.png"

    plt.savefig(
     plot_path,
     dpi=300,
     bbox_inches="tight"
    )

    plt.close()

    print(f"SHAP summary plot saved to: {plot_path}")

    output_path = output_dir / "shap_feature_importance.csv"

    importance.to_csv(output_path, index=False)

    print(f"\nReport saved to: {output_path}")


if __name__ == "__main__":
    main()