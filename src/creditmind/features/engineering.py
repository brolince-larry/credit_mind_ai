"""Domain feature engineering for CreditMind AI."""
import polars as pl

# Features created by build_features (for reporting / modeling reference)
NEW_FEATURES = [
    "AGE_YEARS",
    "YEARS_EMPLOYED",
    "YEARS_REGISTRATION",
    "YEARS_ID_PUBLISHED",
    "CREDIT_TO_INCOME_RATIO",
    "ANNUITY_TO_INCOME_RATIO",
    "GOODS_PRICE_TO_CREDIT",
    "INCOME_PER_FAMILY_MEMBER",
    "EMPLOYMENT_TO_AGE_RATIO",
    "CREDIT_TO_GOODS_RATIO",
    "HAS_CHILDREN",
    "DOCUMENTS_PROVIDED_COUNT",
    "IS_WEEKEND_APPLICATION",
]


def build_features(df: pl.DataFrame) -> tuple[pl.DataFrame, list]:
    """Add credit-risk domain features. Returns (df, new_feature_names)."""

    def safe_ratio(num, den):
        # Zero denominators -> null ratio (LightGBM handles nulls natively)
        return (
            pl.when(pl.col(den) != 0)
            .then(pl.col(num) / pl.col(den).replace(0, None))
            .otherwise(None)
        )

    original_cols = set(df.columns)   # <-- snapshot BEFORE adding

    df = df.with_columns(
        # --- Time translations (DAYS_* are negative day counts) ---
        (-pl.col("DAYS_BIRTH") / 365.25).alias("AGE_YEARS"),
        (-pl.col("DAYS_EMPLOYED") / 365.25).alias("YEARS_EMPLOYED"),
        (-pl.col("DAYS_REGISTRATION") / 365.25).alias("YEARS_REGISTRATION"),
        (-pl.col("DAYS_ID_PUBLISH") / 365.25).alias("YEARS_ID_PUBLISHED"),

        # --- Ratios: the bread and butter of credit scoring ---
        safe_ratio("AMT_CREDIT", "AMT_INCOME_TOTAL").alias("CREDIT_TO_INCOME_RATIO"),
        safe_ratio("AMT_ANNUITY", "AMT_INCOME_TOTAL").alias("ANNUITY_TO_INCOME_RATIO"),
        safe_ratio("AMT_GOODS_PRICE", "AMT_CREDIT").alias("GOODS_PRICE_TO_CREDIT"),
        safe_ratio("AMT_INCOME_TOTAL", "CNT_FAM_MEMBERS").alias("INCOME_PER_FAMILY_MEMBER"),
        safe_ratio("DAYS_EMPLOYED", "DAYS_BIRTH").alias("EMPLOYMENT_TO_AGE_RATIO"),
        safe_ratio("AMT_CREDIT", "AMT_GOODS_PRICE").alias("CREDIT_TO_GOODS_RATIO"),

        # --- Behavioral flags ---
        (pl.col("CNT_CHILDREN") > 0).cast(pl.Int64).alias("HAS_CHILDREN"),
        pl.sum_horizontal(
            [pl.col("FLAG_DOCUMENT_" + str(i)) for i in range(2, 22)]
        ).alias("DOCUMENTS_PROVIDED_COUNT"),
        pl.col("WEEKDAY_APPR_PROCESS_START").is_in(["SATURDAY", "SUNDAY"])
        .cast(pl.Int64).alias("IS_WEEKEND_APPLICATION"),
    )

    # Report only what was genuinely added (compare against ORIGINAL columns)
    added = [f for f in NEW_FEATURES if f not in original_cols]
    return df, added
