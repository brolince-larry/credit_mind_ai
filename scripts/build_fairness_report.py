"""Write the model's error rates by gender and age, from its test applications, next to the model."""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import pandas as pd
import polars as pl

from creditmind.data.transformation.cleaner import restore_missing
from creditmind.decision.assessment import DEFAULT_MODEL, model_version
from creditmind.governance.fairness import group_metrics, top_share
from creditmind.models.default_prediction.baseline import TARGET
from creditmind.models.default_prediction.splits import four_way_split
from creditmind.scoring.service import ScoringService

FLAGGED_SHARE = 0.10
AGES = ["Under 25", "25 to 34", "35 to 44", "45 to 54", "55 to 64", "65 and over"]


def main():
    service = ScoringService.load_bundle(DEFAULT_MODEL)
    df = restore_missing(pl.read_parquet(PROJECT_ROOT / "data" / "processed" / "application_train_features.parquet"))
    y = df[TARGET].to_numpy()
    test = four_way_split(y)["test"]  # applications the model never learned from
    probability = service.calibrator.predict(service.model.predict_proba(service.schema.transform(df[test]))[:, 1])
    flagged = top_share(probability, FLAGGED_SHARE)
    gender = df["CODE_GENDER"].to_numpy()[test]
    age = pd.cut(df["AGE_YEARS"].to_numpy()[test], [0, 25, 35, 45, 55, 65, 120], right=False,
                 labels=AGES).astype(str)
    groups = {"gender": group_metrics(y[test], flagged, gender), "age": group_metrics(y[test], flagged, age)}
    groups["gender"]["group"] = groups["gender"]["group"].replace({"F": "Women", "M": "Men"})
    groups["age"] = groups["age"].sort_values("group", key=lambda names: names.map(AGES.index))
    report = {
        "model_version": model_version(DEFAULT_MODEL), "applicants": len(test), "flagged_share": FLAGGED_SHARE,
        "groups": {name: table.to_dict("records") for name, table in groups.items()},
    }
    out = DEFAULT_MODEL / "fairness.json"
    out.write_text(json.dumps(report), encoding="utf-8")
    print(f"Saved error rates for {len(test):,} test applications -> {out.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
