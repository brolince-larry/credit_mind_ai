"""Judge the model in use against an unconstrained version and a simple scorecard.

Needs the models from scripts/train_calibrated.py. Changes nothing that is in use.
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import pandas as pd
import polars as pl

from creditmind.data.ingestion.loader import load_csv
from creditmind.data.transformation.cleaner import INCOME_DROP_THRESHOLD, UNEMPLOYED_SENTINEL, restore_missing
from creditmind.decision.assessment import DEFAULT_MODEL
from creditmind.governance.fairness import group_metrics, top_share
from creditmind.models.calibration.calibrator import Calibrator, choose_method
from creditmind.models.challengers.scorecard import Scorecard
from creditmind.models.default_prediction.baseline import ID_COLUMN, TARGET
from creditmind.models.default_prediction.schema import SOCIAL_CIRCLE_COLUMNS
from creditmind.models.default_prediction.splits import four_way_split
from creditmind.models.evaluation.bootstrap import auc_intervals
from creditmind.models.evaluation.metrics import evaluate
from creditmind.scoring.service import ScoringService

CURRENT, UNCONSTRAINED, SCORECARD = "current", "unconstrained", "scorecard"
# one change at a time, each of which should never raise risk
IMPROVEMENTS = {
    "external score 2 higher by 0.1": pl.col("EXT_SOURCE_2") + 0.1,
    "income higher by 20%": pl.col("AMT_INCOME_TOTAL") * 1.2,
    "two more years in the job": pl.col("DAYS_EMPLOYED") - 730,
}


def main():
    bundles = {CURRENT: DEFAULT_MODEL, UNCONSTRAINED: DEFAULT_MODEL.with_name("no_gender_no_social")}
    if not (bundles[UNCONSTRAINED] / "model.pkl").is_file():
        raise SystemExit("Run scripts/train_calibrated.py first.")
    services = {name: ScoringService.load_bundle(path) for name, path in bundles.items()}

    df = restore_missing(pl.read_parquet(PROJECT_ROOT / "data" / "processed" / "application_train_features.parquet"))
    y = df[TARGET].to_numpy()
    parts = four_way_split(y)
    test = parts["test"]

    predictions = {}
    for name, service in services.items():
        X = service.schema.transform(df[test])
        predictions[name] = service.calibrator.predict(service.model.predict_proba(X)[:, 1])

    print("Fitting the scorecard ...")
    inputs = df.drop([ID_COLUMN, TARGET, "CODE_GENDER", *SOCIAL_CIRCLE_COLUMNS]).to_pandas()
    card = Scorecard.fit(inputs.iloc[parts["train"]], y[parts["train"]])
    raw = card.predict(inputs.iloc[parts["calibration"]])
    method, _ = choose_method(raw, y[parts["calibration"]])
    predictions[SCORECARD] = Calibrator.fit(raw, y[parts["calibration"]], method).predict(
        card.predict(inputs.iloc[test]))

    print("Resampling for confidence ranges ...")
    accuracy = pd.DataFrame(auc_intervals(y[test], predictions, baseline=CURRENT))
    other = pd.DataFrame([{"model": name} | evaluate(y[test], p) for name, p in predictions.items()])
    accuracy = accuracy.merge(other.drop(columns="auc"), on="model")

    gender = df["CODE_GENDER"].to_numpy()[test]
    age = pd.cut(df["AGE_YEARS"].to_numpy()[test], [0, 25, 35, 45, 55, 65, 120], right=False,
                 labels=["0-24", "25-34", "35-44", "45-54", "55-64", "65+"]).astype(str)
    fairness = pd.concat(
        group_metrics(y[test], top_share(p, 0.10), groups).assign(model=name, attribute=attribute)
        for name, p in predictions.items() for attribute, groups in [("gender", gender), ("age", age)])

    # does improving someone's position ever make the model score them as riskier?
    raw_rows = load_csv("application_train.csv").filter(
        pl.col(ID_COLUMN).is_in(df[ID_COLUMN].gather(test).implode())
        & (pl.col("AMT_INCOME_TOTAL") <= INCOME_DROP_THRESHOLD)
    ).sample(5000, seed=7)
    behaviour = []
    for change, expression in IMPROVEMENTS.items():
        rows = raw_rows.drop_nulls(expression.meta.root_names())
        if "years" in change:
            rows = rows.filter(pl.col("DAYS_EMPLOYED") != UNEMPLOYED_SENTINEL)
        for name, service in services.items():
            rise = service.score_many(rows.with_columns(expression)) - service.score_many(rows)
            behaviour.append({"change": change, "model": name, "applicants": rows.height,
                              "share_scored_riskier": float((rise > 1e-9).mean()),
                              "largest_rise": float(max(rise.max(), 0))})
    behaviour = pd.DataFrame(behaviour)

    applicant = load_csv("application_train.csv").filter(pl.col(ID_COLUMN) == 100002)
    ages = []
    for years in (22, 25.9, 35, 45, 55, 65):
        row = applicant.with_columns(pl.lit(-round(years * 365.25)).alias("DAYS_BIRTH"))
        ages.append({"age": years} | {name: float(s.score_many(row)[0]) for name, s in services.items()})
    ages = pd.DataFrame(ages)

    reports = PROJECT_ROOT / "artifacts"
    reports.mkdir(exist_ok=True)
    accuracy.to_csv(reports / "challenger_accuracy.csv", index=False)
    fairness.to_csv(reports / "challenger_fairness.csv", index=False)
    behaviour.to_csv(reports / "challenger_behaviour.csv", index=False)
    card.points().to_csv(reports / "scorecard_points.csv", index=False)

    pd.set_option("display.width", 200)
    print("\nACCURACY (95% range; difference is against the current model)\n" + accuracy.round(4).to_string(index=False))
    print("\nDOES AN IMPROVEMENT EVER RAISE RISK?\n" + behaviour.round(4).to_string(index=False))
    print("\nFAIRNESS (riskiest 10% flagged)\n" + fairness.round(3).to_string(index=False))
    print("\nAPPLICANT 100002, ONLY AGE CHANGED\n" + ages.round(3).to_string(index=False))
    print(f"\nScorecard uses {len(card.features)} inputs: {', '.join(card.features)}")
    print("Points table -> artifacts/scorecard_points.csv")


if __name__ == "__main__":
    main()
