"""The model's input contract: which columns it expects, in which order.

Fitted once on training data, then reused for any number of applicants, so a
single application is encoded exactly like the training set was.
"""
import json
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import polars as pl

from creditmind.models.default_prediction.baseline import ID_COLUMN, TARGET

# gender, age, and every column computed from age
PROTECTED_COLUMNS = ["CODE_GENDER", "DAYS_BIRTH", "AGE_YEARS", "EMPLOYMENT_TO_AGE_RATIO"]

# facts about the applicant's acquaintances, not about the applicant
SOCIAL_CIRCLE_COLUMNS = [f"{kind}_{days}_CNT_SOCIAL_CIRCLE" for kind in ("OBS", "DEF") for days in (30, 60)]


@dataclass(frozen=True)
class FeatureSchema:
    # source column -> None if numeric, else its categories in training order
    # (a None category means "value was missing")
    sources: dict[str, list[str | None] | None]

    @classmethod
    def fit(cls, df: pl.DataFrame) -> "FeatureSchema":
        sources = {}
        for name, dtype in df.schema.items():
            if name in (ID_COLUMN, TARGET):
                continue
            if dtype != pl.String:
                sources[name] = None
                continue
            # ask Polars for its own dummy order so we match training exactly
            dummies = df.select(pl.col(name).unique()).to_series().to_frame().sort(name)
            values = {
                f"{name}_{'null' if v is None else v}": v
                for v in dummies[name].to_list()
            }
            ordered = df.select(name).to_dummies().columns
            sources[name] = [values[column] for column in ordered]
        return cls(sources)

    @property
    def columns(self) -> list[str]:
        """Model column names, matching those produced by prepare_xy."""
        raw = []
        for name, categories in self.sources.items():
            if categories is None:
                raw.append(name)
            else:
                raw += [f"{name}_{'null' if c is None else c}" for c in categories]
        return [f"{re.sub(r'[^A-Za-z0-9_]', '_', n)}_{i}" for i, n in enumerate(raw)]

    def transform(self, df: pl.DataFrame) -> pd.DataFrame:
        missing = [name for name in self.sources if name not in df.columns]
        if missing:
            raise ValueError(f"Missing input columns: {missing}")

        expressions = []
        for name, categories in self.sources.items():
            if categories is None:
                expressions.append(pl.col(name).cast(pl.Float64))
                continue
            value = pl.col(name).cast(pl.String)
            for category in categories:
                flag = value.is_null() if category is None else value.eq_missing(pl.lit(category))
                expressions.append(flag.cast(pl.Float64).alias(f"{name}={category}"))

        X = df.select(expressions).to_pandas()
        X.columns = self.columns
        return X

    def unknown_categories(self, df: pl.DataFrame) -> dict[str, list[str]]:
        """Values never seen in training; callers should surface these as warnings."""
        unknown = {}
        for name, categories in self.sources.items():
            if categories is None:
                continue
            new = set(df[name].cast(pl.String).drop_nulls().to_list()) - set(categories)
            if new:
                unknown[name] = sorted(new)
        return unknown

    def save(self, path: Path) -> None:
        Path(path).write_text(json.dumps({"sources": self.sources}, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "FeatureSchema":
        return cls(json.loads(Path(path).read_text(encoding="utf-8"))["sources"])
