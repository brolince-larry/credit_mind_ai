import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import polars as pl
from creditmind.data.ingestion.loader import load_csv  # adjust to your loader
from creditmind.data.validation.quality import (
    missing_value_report,
    duplicate_report,
    target_distribution,
    anomaly_report,
)


def main():
    print("================================")
    print("      DATA QUALITY REPORT")
    print("================================")

    df = load_csv("application_train.csv")

    print(f"\nTotal rows: {df.height:,} | Columns: {df.width}")

    print("\n--- TARGET DISTRIBUTION (class imbalance) ---")
    for label, stats in target_distribution(df).items():
        name = "DEFAULT" if label == 1 else "REPAID"
        print(f"  {name}: {stats['count']:>7,} ({stats['pct']*100:.2f}%)")

    print("\n--- DUPLICATES ---")
    dup = duplicate_report(df)
    print(f"  Duplicate {dup['key']}: {dup['duplicate_count']}")

    print("\n--- ANOMALIES ---")
    for check, count in anomaly_report(df).items():
        print(f"  {check}: {count:,}")

    print("\n--- COLUMNS WITH >30% MISSING ---")
    missing = missing_value_report(df)
    for r in missing["high_missing_columns"]:
        print(f"  {r['column']:<40} {r['null_pct']*100:.1f}%")
    print(f"\n  ({len(missing['high_missing_columns'])} columns flagged)")


if __name__ == "__main__":
    main()