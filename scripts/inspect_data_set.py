
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from creditmind.data.ingestion.loader import (
    validate_dataset_files,
    inspect_csv,
    preview_csv,
)


def main():
    print("\n================================")
    print("         CREDITMIND AI")
    print("         DATA INSPECTOR")
    print("================================")

    result = validate_dataset_files()

    print("\nDATASET VALIDATION")
    print("------------------")
    print(f"Available files: {len(result['available'])}")
    print(f"Missing files: {len(result['missing'])}")

    if result["missing"]:
        print("Missing files:", result["missing"])
        return

    print("\nAll required dataset files found.")

    filename = "application_train.csv"

    print(f"\nSCHEMA INSPECTION: {filename}")
    print("--------------------------------")

    details = inspect_csv(filename)

    for column, dtype in details["column_types"].items():
        print(f"{column:<45} {dtype}")

    print("\nFIRST FIVE APPLICATION RECORDS")
    print("--------------------------------")

    sample = preview_csv(filename, rows=5)
    print(sample)

    print("\nDATA INSPECTION COMPLETED.")


if __name__ == "__main__":
    main()
