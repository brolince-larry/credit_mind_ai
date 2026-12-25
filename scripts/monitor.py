"""Compare recent assessments with the model's reference.

    python scripts/monitor.py [--days 30]        reads the audit database
    python scripts/monitor.py --demo normal      dataset sample, no database
    python scripts/monitor.py --demo drifted     the same, deliberately distorted

Exit code 1 means something needs investigating.
"""
import argparse
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import polars as pl

from creditmind.data.ingestion.loader import load_csv
from creditmind.decision.assessment import DEFAULT_MODEL, AssessmentService, model_version
from creditmind.monitoring.drift import MIN_RECORDS, report
from creditmind.storage.postgres import PostgresStore

DEMO_SIZE = 1000


def demo_records(kind: str) -> list[dict]:
    """Assess a random sample in memory; nothing is written to the audit trail."""
    service = AssessmentService.load(DEFAULT_MODEL, PROJECT_ROOT / "config" / "lending_policy.toml")
    sample = load_csv("application_train.csv").sample(DEMO_SIZE, seed=7)
    if kind == "drifted":
        # incomes fall by 40% and one external score stops arriving
        sample = sample.with_columns(
            pl.col("AMT_INCOME_TOTAL") * 0.6, pl.lit(None, dtype=pl.Float64).alias("EXT_SOURCE_3"))
    fields = service.scoring.input_fields()
    records = []
    for row in sample.iter_rows(named=True):
        inputs = {name: row.get(name) for name in fields} | {"SK_ID_CURR": row["SK_ID_CURR"]}
        records.append({"inputs": inputs, "result": service.assess(inputs), "decision": None})
    return records


def show(result: dict) -> None:
    print(f"\nMODEL {result['model_version']}   records: {result['records']}   "
          f"status: {result['status'].upper()}")
    if result["status"] == "not_enough_data":
        print(f"Drift is not measured below {MIN_RECORDS} applications: chance alone would raise alarms.")
    else:
        shifted = [r for r in result["drift"] if r["level"] != "stable"]
        print(f"{len(result['drift']) - len(shifted)} of {len(result['drift'])} measures are stable.")
        for row in shifted:
            print(f"  [{row['level']:<11}] {row['name']:<28} PSI {row['psi']:.2f}   "
                  f"missing {row['missing_then']:.0%} -> {row['missing_now']:.0%}")
    behaviour = result["behaviour"]
    if behaviour:
        print(f"Needs review: {behaviour['needs_review_share']:.0%}   "
              f"no score: {behaviour['no_score_share']:.1%}")
        print(f"Officer decisions: {behaviour['decisions'] or 'none'}   "
              f"approved despite review: {behaviour['approved_despite_review']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--demo", choices=["normal", "drifted"])
    args = parser.parse_args()

    path = DEFAULT_MODEL / "monitoring_reference.json"
    if not path.is_file():
        raise SystemExit("No reference yet. Run scripts/build_monitoring_reference.py first.")
    reference = json.loads(path.read_text(encoding="utf-8"))
    if reference["model_version"] != model_version(DEFAULT_MODEL):
        raise SystemExit("The model changed since the reference was built. Rebuild it first.")

    if args.demo:
        records = demo_records(args.demo)
    else:
        url = os.environ.get("CREDITMIND_DATABASE_URL")
        if not url:
            raise SystemExit("Set CREDITMIND_DATABASE_URL, or try --demo normal.")
        records = PostgresStore(url).monitoring_records(reference["model_version"], args.days)

    result = report(reference, records)
    out = PROJECT_ROOT / "artifacts" / "monitoring_report.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    show(result)
    print(f"\nFull report -> {out.relative_to(PROJECT_ROOT)}")
    sys.exit(1 if result["status"] == "investigate" else 0)


if __name__ == "__main__":
    main()
