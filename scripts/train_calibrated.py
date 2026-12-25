"""Train, calibrate and compare models with and without gender and age."""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
import polars as pl
from sklearn.metrics import r2_score, roc_auc_score

from creditmind.data.ingestion.loader import load_csv
from creditmind.data.transformation.cleaner import EXTERNAL_SCORES, fit_medians, restore_missing
from creditmind.governance.fairness import group_metrics, top_share
from creditmind.models.calibration.calibrator import Calibrator, choose_method
from creditmind.models.default_prediction.baseline import TARGET, fit_lgbm
from creditmind.models.default_prediction.monotonic import constraints_for
from creditmind.models.default_prediction.schema import PROTECTED_COLUMNS, SOCIAL_CIRCLE_COLUMNS, FeatureSchema
from creditmind.models.default_prediction.splits import four_way_split
from creditmind.models.evaluation.metrics import evaluate, reliability_table

FLAG_SHARE = 0.10
# name -> (columns the model may not see, keep missing external scores as missing)
VARIANTS = {
    "with_gender_age": ([], False),
    "without_gender": (["CODE_GENDER"], False),
    "without_gender_age": (PROTECTED_COLUMNS, False),
    "without_gender_missing_kept": (["CODE_GENDER"], True),
    "no_gender_no_social": (["CODE_GENDER"] + SOCIAL_CIRCLE_COLUMNS, True),
    "no_gender_no_age_no_social": (PROTECTED_COLUMNS + SOCIAL_CIRCLE_COLUMNS, True),
    "no_gender_no_social_monotonic": (["CODE_GENDER"] + SOCIAL_CIRCLE_COLUMNS, True),
}


def without_scores(df, keep_missing, medians):
    """The same applicants as if they had supplied no external scores."""
    return df.with_columns(
        [pl.lit(None if keep_missing else medians[c], dtype=pl.Float64).alias(c) for c in EXTERNAL_SCORES]
        + [pl.lit(1, dtype=pl.Int64).alias(f"{c}_MISSING") for c in EXTERNAL_SCORES]
    )


def main():
    df = pl.read_parquet(PROJECT_ROOT / "data" / "processed" / "application_train_features.parquet")
    y = df[TARGET].to_numpy()
    parts = four_way_split(y)
    print({name: len(idx) for name, idx in parts.items()})

    test = parts["test"]
    gender = df["CODE_GENDER"].to_numpy()[test]
    age = pd.cut(df["AGE_YEARS"].to_numpy()[test], [0, 25, 35, 45, 55, 65, 120], right=False,
                 labels=["0-24", "25-34", "35-44", "45-54", "55-64", "65+"]).astype(str)
    medians = fit_medians(load_csv("application_train.csv"))

    summary, fairness, reliability, missing = [], [], [], []
    for variant, (excluded, keep_missing) in VARIANTS.items():
        print(f"\nTraining {variant} ...")
        data = restore_missing(df) if keep_missing else df
        fill = {k: v for k, v in medians.items() if not (keep_missing and k in EXTERNAL_SCORES)}
        schema = FeatureSchema.fit(data.drop(excluded))
        X = schema.transform(data)
        model = fit_lgbm(X.iloc[parts["train"]], y[parts["train"]],
                         X.iloc[parts["stop"]], y[parts["stop"]],
                         monotone_constraints=constraints_for(schema) if variant.endswith("_monotonic") else None)

        cal = parts["calibration"]
        cal_raw = model.predict_proba(X.iloc[cal])[:, 1]
        method, cv_scores = choose_method(cal_raw, y[cal])
        calibrator = Calibrator.fit(cal_raw, y[cal], method)

        raw = model.predict_proba(X.iloc[test])[:, 1]
        calibrated = calibrator.predict(raw)
        for stage, probability in [("raw", raw), ("calibrated", calibrated)]:
            summary.append({"variant": variant, "stage": stage, "method": method,
                            "features": X.shape[1], **evaluate(y[test], probability)})
        reliability.append(reliability_table(y[test], calibrated).assign(variant=variant))

        stripped = schema.transform(without_scores(data[test], keep_missing, medians))
        removed = calibrator.predict(model.predict_proba(stripped)[:, 1])
        missing.append({"variant": variant, "mean_pd_as_supplied": calibrated.mean(),
                        "mean_pd_scores_removed": removed.mean(),
                        "share_looking_safer_without_scores": (removed < calibrated).mean()})

        flagged = top_share(raw, FLAG_SHARE)
        for attribute, groups in [("gender", gender), ("age", age)]:
            fairness.append(group_metrics(y[test], flagged, groups)
                            .assign(variant=variant, attribute=attribute))

        bundle = PROJECT_ROOT / "models" / "candidates" / variant
        bundle.mkdir(parents=True, exist_ok=True)
        joblib.dump(model, bundle / "model.pkl")
        schema.save(bundle / "feature_schema.json")
        calibrator.save(bundle / "calibrator.json")
        (bundle / "cleaning_medians.json").write_text(json.dumps(fill, indent=1), encoding="utf-8")

    # Can the remaining columns still reveal what we removed?
    X = FeatureSchema.fit(df.drop(PROTECTED_COLUMNS)).transform(df)
    train = parts["train"]
    known = df["CODE_GENDER"].to_numpy() != "XNA"
    female = df["CODE_GENDER"].to_numpy() == "F"
    years = df["AGE_YEARS"].to_numpy()
    settings = dict(n_estimators=100, n_jobs=2, verbosity=-1, random_state=42)
    gender_model = lgb.LGBMClassifier(**settings).fit(X.iloc[train[known[train]]], female[train[known[train]]])
    age_model = lgb.LGBMRegressor(**settings).fit(X.iloc[train], years[train])
    keep = test[known[test]]
    proxy = {
        "gender_auc": roc_auc_score(female[keep], gender_model.predict_proba(X.iloc[keep])[:, 1]),
        "age_r2": r2_score(years[test], age_model.predict(X.iloc[test])),
    }

    reports = PROJECT_ROOT / "artifacts"
    reports.mkdir(exist_ok=True)
    summary, fairness = pd.DataFrame(summary), pd.concat(fairness)
    summary.to_csv(reports / "model_comparison.csv", index=False)
    fairness.to_csv(reports / "model_comparison_fairness.csv", index=False)
    pd.concat(reliability).to_csv(reports / "calibration_reliability.csv", index=False)
    supplied = sum((1 - df[f"{c}_MISSING"].to_numpy()) for c in EXTERNAL_SCORES)
    by_count = pd.DataFrame([{"scores_supplied": n, "applicants": int((supplied == n).sum()),
                              "default_rate": y[supplied == n].mean()} for n in range(4)])
    by_count.to_csv(reports / "default_rate_by_scores_supplied.csv", index=False)
    missing = pd.DataFrame(missing)
    missing.to_csv(reports / "missing_score_stress_test.csv", index=False)
    pd.DataFrame([proxy]).to_csv(reports / "proxy_check.csv", index=False)

    pd.set_option("display.width", 200)
    print("\nTEST SET RESULTS\n" + summary.round(4).to_string(index=False))
    print(f"\nFAIRNESS (riskiest {FLAG_SHARE:.0%} flagged)\n" + fairness.round(3).to_string(index=False))
    print("\nRELIABILITY (calibrated)\n" + pd.concat(reliability).round(4).to_string(index=False))
    print("\nACTUAL DEFAULT RATE BY EXTERNAL SCORES SUPPLIED\n" + by_count.round(4).to_string(index=False))
    print("\nSTRESS TEST: remove all external scores from test applicants\n" + missing.round(3).to_string(index=False))
    print(f"\nPROXY CHECK: gender predictable with AUC {proxy['gender_auc']:.3f} (0.5 = not at all); "
          f"age explained R2 {proxy['age_r2']:.3f} (0 = not at all)")


if __name__ == "__main__":
    main()
