import sys
from pathlib import Path

import joblib
import polars as pl
import pandas as pd
import numpy as np

from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    roc_auc_score,
    confusion_matrix
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from creditmind.models.default_prediction.baseline import prepare_xy

def main():

    print("===================================")
    print(" CREDITMIND - FAIRNESS AUDIT")
    print("===================================")

    # Load processed dataset
    data_path = (
        PROJECT_ROOT / "data" / "processed"
        / "application_train_features.parquet"
    )

    df = pl.read_parquet(data_path)

    # Load existing trained model
    model_path = PROJECT_ROOT / "models" / "baseline_lgbm.pkl"
    model = joblib.load(model_path)

    # Prepare model features
    X, y = prepare_xy(df)

    # Recreate the original validation split
    indices = np.arange(len(y))

    train_idx, valid_idx = train_test_split(
        indices,
        test_size=0.2,
        random_state=42,
        stratify=y
    )

    X_valid = X.iloc[valid_idx]
    y_valid = y[valid_idx]

    # Generate predictions for validation applicants
    probabilities = model.predict_proba(X_valid)[:, 1]

    predictions = (probabilities >= 0.5).astype(int)
        # Analyse classification threshold sensitivity
    print("\nTHRESHOLD SENSITIVITY ANALYSIS")

    threshold_results = []

    for threshold in [0.05, 0.10, 0.15, 0.20, 0.25, 0.50]:

        threshold_predictions = (
            probabilities >= threshold
        ).astype(int)

        tn, fp, fn, tp = confusion_matrix(
            y_valid,
            threshold_predictions,
            labels=[0, 1]
        ).ravel()

        threshold_results.append({
            "threshold": threshold,
            "high_risk_rate": threshold_predictions.mean(),
            "precision": tp / (tp + fp) if (tp + fp) else 0,
            "recall": tp / (tp + fn) if (tp + fn) else 0,
            "false_positive_rate": fp / (fp + tn) if (fp + tn) else 0,
            "false_negative_rate": fn / (fn + tp) if (fn + tp) else 0
        })

    threshold_report = pd.DataFrame(threshold_results)

    print(threshold_report.to_string(index=False))

    print(f"\nValidation applications: {len(valid_idx):,}")
    print("Predictions generated successfully.")
        # Prepare gender information for validation applicants
    gender = df["CODE_GENDER"].to_pandas().iloc[valid_idx]

    results = []

    for group in gender.unique():

        mask = gender == group

        group_actual = y_valid[mask]
        group_predictions = predictions[mask]
        group_probabilities = probabilities[mask]

        tn, fp, fn, tp = confusion_matrix(
            group_actual,
            group_predictions,
            labels=[0, 1]
        ).ravel()

        results.append({
            "gender": group,
            "applicants": len(group_actual),
            "actual_default_rate": group_actual.mean(),
            "predicted_high_risk_rate": group_predictions.mean(),
            "false_positive_rate": fp / (fp + tn) if (fp + tn) else 0,
            "false_negative_rate": fn / (fn + tp) if (fn + tp) else 0,
            "auc": roc_auc_score(
                group_actual,
                group_probabilities
            ) if len(np.unique(group_actual)) > 1 else np.nan
        })

    gender_report = pd.DataFrame(results)

        # Compare gender fairness across different thresholds
    print("\nGENDER FAIRNESS BY THRESHOLD")

    fairness_thresholds = [0.10, 0.15, 0.20, 0.25]

    threshold_gender_results = []

    for threshold in fairness_thresholds:

        threshold_predictions = (
            probabilities >= threshold
        ).astype(int)

        for group in gender.unique():

            mask = gender == group

            group_actual = y_valid[mask]
            group_predictions = threshold_predictions[mask]

            tn, fp, fn, tp = confusion_matrix(
                group_actual,
                group_predictions,
                labels=[0, 1]
            ).ravel()

            threshold_gender_results.append({
                "threshold": threshold,
                "gender": group,
                "applicants": len(group_actual),
                "high_risk_rate": group_predictions.mean(),
                "precision": tp / (tp + fp) if (tp + fp) else 0,
                "recall": tp / (tp + fn) if (tp + fn) else 0,
                "false_positive_rate": (
                    fp / (fp + tn) if (fp + tn) else 0
                ),
                "false_negative_rate": (
                    fn / (fn + tp) if (fn + tp) else 0
                )
            })

    threshold_gender_report = pd.DataFrame(
        threshold_gender_results
    )

    print(threshold_gender_report.to_string(index=False))
        # Analyse fairness across age groups
    print("\nAGE GROUP FAIRNESS BY THRESHOLD")

    age = df["AGE_YEARS"].to_pandas().iloc[valid_idx]

    age_groups = pd.cut(
        age,
        bins=[0, 25, 35, 45, 55, 65, 120],
        labels=[
            "Under 25",
            "25-34",
            "35-44",
            "45-54",
            "55-64",
            "65+"
        ],
        right=False
    )

    age_threshold_results = []

    for threshold in fairness_thresholds:

        threshold_predictions = (
            probabilities >= threshold
        ).astype(int)

        for group in age_groups.dropna().unique():

            mask = (age_groups == group).to_numpy()

            group_actual = y_valid[mask]
            group_predictions = threshold_predictions[mask]

            tn, fp, fn, tp = confusion_matrix(
                group_actual,
                group_predictions,
                labels=[0, 1]
            ).ravel()

            age_threshold_results.append({
        "threshold": threshold,
        "age_group": group,
        "applicants": len(group_actual),
            "actual_defaults": int(group_actual.sum()),
            "actual_default_rate": group_actual.mean(),
            "high_risk_rate": group_predictions.mean(),
            "precision": tp / (tp + fp) if (tp + fp) else 0,
            "recall": tp / (tp + fn) if (tp + fn) else 0,
            "false_positive_rate": (
             fp / (fp + tn) if (fp + tn) else 0
         ),
         "false_negative_rate": (
              fn / (fn + tp) if (fn + tp) else 0
         ),
        "auc": (
        roc_auc_score(group_actual, probabilities[mask])
        if len(np.unique(group_actual)) > 1 else np.nan
        )
    })

    age_report = pd.DataFrame(age_threshold_results)

    print(age_report.to_string(index=False))
        # Save fairness audit reports
    artifacts_dir = PROJECT_ROOT / "artifacts"
    artifacts_dir.mkdir(exist_ok=True)

    threshold_report.to_csv(
        artifacts_dir / "threshold_sensitivity_report.csv",
        index=False
    )

    threshold_gender_report.to_csv(
        artifacts_dir / "gender_fairness_report.csv",
        index=False
    )

    age_report.to_csv(
        artifacts_dir / "age_fairness_report.csv",
        index=False
    )

    print("\nFairness reports saved successfully.")

if __name__ == "__main__":
    main()