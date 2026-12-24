"""Assess one application: python scripts/assess_application.py [SK_ID_CURR]"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import polars as pl

from creditmind.data.ingestion.loader import load_csv
from creditmind.decision.assessment import AssessmentService

MODEL = PROJECT_ROOT / "models" / "candidates" / "without_gender_missing_kept"
POLICY = PROJECT_ROOT / "config" / "lending_policy.toml"


def main():
    if not (MODEL / "model.pkl").is_file():
        raise SystemExit("Model not found. Run scripts/train_calibrated.py first.")

    applications = load_csv("application_train.csv")
    wanted = int(sys.argv[1]) if len(sys.argv) > 1 else applications["SK_ID_CURR"][0]
    rows = applications.filter(pl.col("SK_ID_CURR") == wanted)
    if rows.is_empty():
        raise SystemExit(f"No application with SK_ID_CURR {wanted}")

    result = AssessmentService.load(MODEL, POLICY).assess(rows.row(0, named=True))

    print(f"\nAPPLICATION {result['application_id']}   status: {result['status']}")
    if result["model"]:
        kind = "calibrated" if result["model"]["calibrated"] else "uncalibrated"
        print(f"Model probability of default: {result['model']['probability_of_default']:.1%} ({kind})")
    print(f"\nPolicy checks ({result['policy_version']})")
    for check in result["checks"]:
        print(f"  [{check['status']:<13}] {check['message']}")
    for warning in result["warnings"]:
        print(f"WARNING: {warning}")


if __name__ == "__main__":
    main()
