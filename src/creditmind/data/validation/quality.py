"""Data quality checks for CreditMind AI."""
import polars as pl


def missing_value_report(df: pl.DataFrame, threshold: float = 0.30) -> dict:
    """Flag columns with high missing rates."""
    total = df.height
    report = []
    for col in df.columns:
        null_count = df[col].null_count()
        pct = null_count / total
        report.append({
            "column": col,
            "null_count": null_count,
            "null_pct": round(pct, 4),
        })
    report.sort(key=lambda x: x["null_pct"], reverse=True)
    high_missing = [r for r in report if r["null_pct"] > threshold]
    return {
        "total_rows": total,
        "high_missing_columns": high_missing,
        "full_report": report,
    }


def duplicate_report(df: pl.DataFrame, key: str = "SK_ID_CURR") -> dict:
    """Check primary key uniqueness."""
    dupes = df.height - df[key].n_unique()
    return {"key": key, "duplicate_count": dupes}


def target_distribution(df: pl.DataFrame, target: str = "TARGET") -> dict:
    """Check class imbalance."""
    counts = df[target].value_counts().sort(target)
    total = df.height
    dist = {
        int(row[target]): {
            "count": row["count"],
            "pct": round(row["count"] / total, 4),
        }
        for row in counts.iter_rows(named=True)
    }
    return dist


def anomaly_report(df: pl.DataFrame) -> dict:
    """Catch known Home Credit data traps."""
    return {
        "unemployed_placeholder": int(
            (df["DAYS_EMPLOYED"] == 365243).sum()
        ),
        "negative_days_birth": int((df["DAYS_BIRTH"] > 0).sum()),
        "income_outliers_over_10m": int(
            (df["AMT_INCOME_TOTAL"] > 10_000_000).sum()
        ),
        "max_children": int(df["CNT_CHILDREN"].max()),
        "credit_greater_than_income": int(
            (df["AMT_CREDIT"] > df["AMT_INCOME_TOTAL"]).sum()
        ),
    }