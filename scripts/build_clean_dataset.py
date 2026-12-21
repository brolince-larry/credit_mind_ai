import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from creditmind.data.ingestion.loader import load_csv
from creditmind.data.transformation.cleaner import clean_application


def main():
    print("================================")
    print("      BUILDING CLEAN DATASET")
    print("================================")

    df = load_csv("application_train.csv")
    print(f"\nRaw:      {df.height:,} rows x {df.width} cols")

    df_clean, report = clean_application(df)
    shape = report["final_shape"]
    print(f"Cleaned:  {shape[0]:,} rows x {shape[1]} cols")
    print(f"\nRows dropped (income errors): {report['rows_dropped_income_errors']}")
    print(f"Columns dropped ({len(report['columns_dropped_sparse'])})")

    out_dir = PROJECT_ROOT / "data" / "processed"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "application_train_clean.parquet"
    df_clean.write_parquet(out_path)
    print(f"\nSaved -> {out_path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()