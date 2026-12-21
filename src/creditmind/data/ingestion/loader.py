
from pathlib import Path
import polars as pl


PROJECT_ROOT = Path(__file__).resolve().parents[4]
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"

REQUIRED_FILES = [
    "application_train.csv",
    "application_test.csv",
    "bureau.csv",
    "bureau_balance.csv",
    "credit_card_balance.csv",
    "installments_payments.csv",
    "POS_CASH_balance.csv",
    "previous_application.csv",
    "HomeCredit_columns_description.csv",
    "sample_submission.csv",
]


def validate_dataset_files():
    """Verify that all required dataset files exist."""

    available = []
    missing = []

    for filename in REQUIRED_FILES:
        filepath = RAW_DATA_DIR / filename

        if filepath.is_file():
            available.append(filename)
        else:
            missing.append(filename)

    return {
        "available": available,
        "missing": missing,
        "valid": not missing,
    }


def inspect_csv(filename: str):
    """Inspect CSV columns and inferred data types."""

    filepath = RAW_DATA_DIR / filename

    if not filepath.is_file():
        raise FileNotFoundError(f"Dataset not found: {filepath}")

    lazy_frame = pl.scan_csv(
        filepath,
        infer_schema_length=1000,
        try_parse_dates=False,
    )

    schema = lazy_frame.collect_schema()

    return {
        "filename": filename,
        "columns": schema.names(),
        "column_types": {
            column: str(dtype)
            for column, dtype in schema.items()
        },
    }


def preview_csv(filename: str, rows: int = 5):
    """Read a small sample without loading the entire dataset."""

    filepath = RAW_DATA_DIR / filename

    if not filepath.is_file():
        raise FileNotFoundError(f"Dataset not found: {filepath}")

    return pl.read_csv(
        filepath,
        n_rows=rows,
        infer_schema_length=1000,
    )
def load_csv(filename: str) -> pl.DataFrame:
    data_dir = PROJECT_ROOT / "data" / "raw"  # adjust to your path
    return pl.read_csv(data_dir / filename, null_values=["", "NA", "null"])
