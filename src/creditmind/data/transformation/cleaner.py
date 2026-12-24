"""Clean application_train.csv for CreditMind AI."""
import polars as pl

UNEMPLOYED_SENTINEL = 365_243
DROP_MISSING_THRESHOLD = 0.60      # drop columns more than 60% missing
INCOME_DROP_THRESHOLD = 10_000_000 # drop the 3 known income errors
MAX_CHILDREN = 5

_PROTECTED_COLUMNS = {"SK_ID_CURR", "TARGET", "EXT_SOURCE_1"}
# EXT_SOURCE_1 is 56% missing but EXT sources are the strongest
# predictors in this dataset -> keep it, impute, and add a flag.


MEDIAN_COLUMNS = ["AMT_ANNUITY", "AMT_GOODS_PRICE", "DAYS_LAST_PHONE_CHANGE",
                  "EXT_SOURCE_1", "EXT_SOURCE_2", "EXT_SOURCE_3",
                  "DAYS_EMPLOYED"]
ZERO_PREFIXES = ("OBS_", "DEF_", "AMT_REQ_CREDIT_BUREAU")


def _fix_anomalies(df: pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(
        (pl.col("DAYS_EMPLOYED") == UNEMPLOYED_SENTINEL)
        .cast(pl.Int64).alias("FLAG_UNEMPLOYED"),
        pl.when(pl.col("DAYS_EMPLOYED") == UNEMPLOYED_SENTINEL)
        .then(None)
        .otherwise(pl.col("DAYS_EMPLOYED"))
        .alias("DAYS_EMPLOYED"),
        pl.col("CNT_CHILDREN").clip(upper_bound=MAX_CHILDREN),
        pl.col("CNT_FAM_MEMBERS").clip(upper_bound=6),
    )


def _fill_missing(df: pl.DataFrame, medians: dict) -> pl.DataFrame:
    # Missingness flags BEFORE imputation
    df = df.with_columns(
        [pl.col(c).is_null().cast(pl.Int64).alias(c + "_MISSING")
         for c in ["EXT_SOURCE_1", "EXT_SOURCE_2", "EXT_SOURCE_3"]
         if c in df.columns]
    )

    df = df.with_columns(
        [pl.col(c).fill_null(value) for c, value in medians.items()
         if c in df.columns]
    )

    fill_exprs = [pl.col("OCCUPATION_TYPE").fill_null("UNKNOWN")]
    fill_exprs += [
        pl.col(c).fill_null(0)
        for c in df.columns
        if c.startswith(ZERO_PREFIXES)
    ]
    return df.with_columns(fill_exprs)


def fit_medians(df: pl.DataFrame) -> dict:
    """Learn the fill values from raw training data."""
    df = _fix_anomalies(df.filter(pl.col("AMT_INCOME_TOTAL") <= INCOME_DROP_THRESHOLD))
    # Median = robust to the heavy right-skew in financial data
    return {c: df[c].median() for c in MEDIAN_COLUMNS if c in df.columns}


def apply_cleaning(df: pl.DataFrame, medians: dict) -> pl.DataFrame:
    """Clean new applications with saved medians. Never drops rows."""
    income = df["AMT_INCOME_TOTAL"]
    if income.null_count() or (income > INCOME_DROP_THRESHOLD).any():
        raise ValueError("AMT_INCOME_TOTAL is missing or implausibly high; needs manual review.")
    # a lone missing value arrives as an all-null column with no numeric type
    df = df.with_columns([pl.col(c).cast(pl.Float64) for c in medians if c in df.columns])
    return _fill_missing(_fix_anomalies(df), medians)


EXTERNAL_SCORES = ["EXT_SOURCE_1", "EXT_SOURCE_2", "EXT_SOURCE_3"]


def restore_missing(df: pl.DataFrame, columns=EXTERNAL_SCORES) -> pl.DataFrame:
    """Undo median filling in an already cleaned dataset, using the _MISSING flags.

    Applications scored live get the same treatment when the saved medians
    simply leave these columns out.
    """
    return df.with_columns(
        pl.when(pl.col(f"{c}_MISSING") == 1).then(None).otherwise(pl.col(c)).alias(c)
        for c in columns
    )


def clean_application(df: pl.DataFrame) -> tuple[pl.DataFrame, dict]:
    """Return cleaned DataFrame + a report of every decision made."""
    report = {}
    medians = fit_medians(df)

    # --- 1. Drop rows we cant trust, fix known anomalies ---
    n0 = df.height
    df = df.filter(pl.col("AMT_INCOME_TOTAL") <= INCOME_DROP_THRESHOLD)
    report["rows_dropped_income_errors"] = n0 - df.height
    df = _fix_anomalies(df)

    # --- 2. Drop columns that are mostly empty ---
    to_drop = []
    for col in df.columns:
        if col in _PROTECTED_COLUMNS:
            continue
        if df[col].null_count() / df.height > DROP_MISSING_THRESHOLD:
            to_drop.append(col)
    df = df.drop(to_drop)
    report["columns_dropped_sparse"] = to_drop

    # --- 3. Flag and fill missing values ---
    df = _fill_missing(df, medians)

    report["final_shape"] = (df.height, df.width)
    return df, report
