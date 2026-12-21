"""Clean application_train.csv for CreditMind AI."""
import polars as pl

UNEMPLOYED_SENTINEL = 365_243
DROP_MISSING_THRESHOLD = 0.60      # drop columns more than 60% missing
INCOME_DROP_THRESHOLD = 10_000_000 # drop the 3 known income errors
MAX_CHILDREN = 5

_PROTECTED_COLUMNS = {"SK_ID_CURR", "TARGET", "EXT_SOURCE_1"}
# EXT_SOURCE_1 is 56% missing but EXT sources are the strongest
# predictors in this dataset -> keep it, impute, and add a flag.


def clean_application(df: pl.DataFrame) -> tuple[pl.DataFrame, dict]:
    """Return cleaned DataFrame + a report of every decision made."""
    report = {}

    # --- 1. Drop rows we cant trust, fix known anomalies ---
    n0 = df.height
    df = df.filter(pl.col("AMT_INCOME_TOTAL") <= INCOME_DROP_THRESHOLD)
    report["rows_dropped_income_errors"] = n0 - df.height

    df = df.with_columns(
        (pl.col("DAYS_EMPLOYED") == UNEMPLOYED_SENTINEL)
        .cast(pl.Int64).alias("FLAG_UNEMPLOYED"),
        pl.when(pl.col("DAYS_EMPLOYED") == UNEMPLOYED_SENTINEL)
        .then(None)
        .otherwise(pl.col("DAYS_EMPLOYED"))
        .alias("DAYS_EMPLOYED"),
        pl.col("CNT_CHILDREN").clip(upper_bound=MAX_CHILDREN),
        pl.col("CNT_FAM_MEMBERS").clip(upper_bound=6),
    )

    # --- 2. Drop columns that are mostly empty ---
    to_drop = []
    for col in df.columns:
        if col in _PROTECTED_COLUMNS:
            continue
        if df[col].null_count() / df.height > DROP_MISSING_THRESHOLD:
            to_drop.append(col)
    df = df.drop(to_drop)
    report["columns_dropped_sparse"] = to_drop

    # --- 3a. Missingness flags BEFORE imputation ---
    df = df.with_columns(
        [pl.col(c).is_null().cast(pl.Int64).alias(c + "_MISSING")
         for c in ["EXT_SOURCE_1", "EXT_SOURCE_2", "EXT_SOURCE_3"]
         if c in df.columns]
    )

    # --- 3b. Imputation ---
    # Median = robust to the heavy right-skew in financial data
    median_cols = ["AMT_ANNUITY", "AMT_GOODS_PRICE", "DAYS_LAST_PHONE_CHANGE",
                   "EXT_SOURCE_1", "EXT_SOURCE_2", "EXT_SOURCE_3",
                   "DAYS_EMPLOYED"]
    df = df.with_columns(
        [pl.col(c).fill_null(pl.col(c).median()) for c in median_cols
         if c in df.columns]
    )

    # --- 3c. Categorical zeros + one flat expr list (no mixing!) ---
    fill_exprs = [pl.col("OCCUPATION_TYPE").fill_null("UNKNOWN")]
    fill_exprs += [
        pl.col(c).fill_null(0)
        for c in df.columns
        if c.startswith(("OBS_", "DEF_", "AMT_REQ_CREDIT_BUREAU"))
    ]
    df = df.with_columns(fill_exprs)

    report["final_shape"] = (df.height, df.width)
    return df, report
