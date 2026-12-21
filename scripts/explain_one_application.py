import sys
from pathlib import Path

import joblib
import polars as pl
import shap
import pandas as pd
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from creditmind.models.default_prediction.baseline import prepare_xy
from creditmind.explainability.shap_explainer import CreditRiskExplainer

def main():

    print("===================================")
    print(" CREDITMIND - INDIVIDUAL EXPLANATION")
    print("===================================")

    # Load processed loan applications
    data_path = (
        PROJECT_ROOT / "data" / "processed"
        / "application_train_features.parquet"
    )

    df = pl.read_parquet(data_path)

    # Load the existing trained model
    model_path = PROJECT_ROOT / "models" / "baseline_lgbm.pkl"
    model = joblib.load(model_path)

    # Prepare features using the training preparation function
    X, y = prepare_xy(df)

    # Select one applicant for explanation
    applicant = X.iloc[[0]]

    # Predict probability of default
    probability = model.predict_proba(applicant)[0, 1]

    print("\nApplicant selected successfully.")
    print(f"Probability of default: {probability:.2%}")

    if probability >= 0.5:
        print("Model prediction: Higher predicted risk")
    else:
        print("Model prediction: Lower predicted risk")
    # Initialize SHAP explainer
    explainer = CreditRiskExplainer(
        model=model,
        feature_names=list(X.columns)
    )

    # Calculate SHAP values for this applicant
    shap_values = explainer.calculate_shap_values(applicant)

    # Handle binary classification output
    if isinstance(shap_values, list):
        shap_values = shap_values[-1]

    # Extract the selected applicant's contributions
    contributions = pd.DataFrame({
        "feature": X.columns,
        "applicant_value": applicant.iloc[0].values,
        "shap_value": shap_values[0]
    })

    # Sort features by their contribution
    contributions = contributions.sort_values(
        by="shap_value",
        ascending=False
    )

    print("\nTOP 10 FACTORS INCREASING RISK")
    print(
        contributions.head(10).to_string(index=False)
    )

    print("\nTOP 10 FACTORS REDUCING RISK")
    print(
        contributions.tail(10)
        .sort_values("shap_value")
        .to_string(index=False)
    )  
        # Create individual SHAP explanation
    tree_explainer = shap.TreeExplainer(model)

    local_shap_values = tree_explainer.shap_values(applicant)

    # Handle binary classification output
    if isinstance(local_shap_values, list):
        local_shap_values = local_shap_values[-1]

    # Get the model's baseline output
    base_value = tree_explainer.expected_value

    if isinstance(base_value, (list, tuple)):
        base_value = base_value[-1]

    if hasattr(base_value, "ndim") and base_value.ndim > 0:
        base_value = base_value[-1]

    # Build a SHAP explanation for the selected applicant
    explanation = shap.Explanation(
        values=local_shap_values[0],
        base_values=float(base_value),
        data=applicant.iloc[0].values,
        feature_names=list(applicant.columns)
    )

    # Generate waterfall visualization
    shap.plots.waterfall(
        explanation,
        max_display=15,
        show=False
    )

    plt.title("CreditMind AI - Individual Risk Explanation")
    plt.tight_layout()

    # Save the chart
    output_dir = PROJECT_ROOT / "artifacts"
    output_dir.mkdir(exist_ok=True)

    chart_path = output_dir / "individual_shap_waterfall.png"

    plt.savefig(
        chart_path,
        dpi=300,
        bbox_inches="tight"
    )

    plt.close()

    print(f"\nIndividual SHAP chart saved to: {chart_path}")      


if __name__ == "__main__":
    main()