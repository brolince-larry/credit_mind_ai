"""Raw loan application -> probability of default, the way training did it."""
import json
from pathlib import Path

import joblib
import polars as pl

from creditmind.data.transformation.cleaner import apply_cleaning
from creditmind.explainability.factors import top_factors
from creditmind.features.engineering import NEW_FEATURES, build_features
from creditmind.models.calibration.calibrator import Calibrator
from creditmind.models.default_prediction.schema import FeatureSchema

# columns the pipeline creates itself, so callers never send them
DERIVED = set(NEW_FEATURES) | {"FLAG_UNEMPLOYED"} | {f"EXT_SOURCE_{i}_MISSING" for i in (1, 2, 3)}
# raw columns cleaning and feature building read, even if the model does not
PIPELINE_NUMBERS = [
    "AMT_INCOME_TOTAL", "AMT_CREDIT", "AMT_ANNUITY", "AMT_GOODS_PRICE", "DAYS_BIRTH",
    "DAYS_EMPLOYED", "DAYS_REGISTRATION", "DAYS_ID_PUBLISH", "CNT_CHILDREN",
    "CNT_FAM_MEMBERS", "EXT_SOURCE_1", "EXT_SOURCE_2", "EXT_SOURCE_3",
] + [f"FLAG_DOCUMENT_{i}" for i in range(2, 22)]
PIPELINE_TEXT = ["OCCUPATION_TYPE", "WEEKDAY_APPR_PROCESS_START"]


class ScoringService:

    def __init__(self, model, schema: FeatureSchema, medians: dict,
                 calibrator: Calibrator | None = None):
        self.model = model
        self.schema = schema
        self.medians = medians
        self.calibrator = calibrator

    @classmethod
    def load(cls, models_dir: Path) -> "ScoringService":
        models_dir = Path(models_dir)
        return cls(
            joblib.load(models_dir / "baseline_lgbm.pkl"),
            FeatureSchema.load(models_dir / "feature_schema.json"),
            json.loads((models_dir / "cleaning_medians.json").read_text(encoding="utf-8")),
        )

    @classmethod
    def load_bundle(cls, bundle_dir: Path) -> "ScoringService":
        """Load a calibrated model saved by scripts/train_calibrated.py."""
        bundle_dir = Path(bundle_dir)
        return cls(
            joblib.load(bundle_dir / "model.pkl"),
            FeatureSchema.load(bundle_dir / "feature_schema.json"),
            json.loads((bundle_dir / "cleaning_medians.json").read_text(encoding="utf-8")),
            Calibrator.load(bundle_dir / "calibrator.json"),
        )

    def input_fields(self) -> dict[str, type]:
        """Raw fields an application may contain, with the type of each."""
        fields = {
            name: float if categories is None else str
            for name, categories in self.schema.sources.items() if name not in DERIVED
        }
        fields.update({name: float for name in PIPELINE_NUMBERS})
        fields.update({name: str for name in PIPELINE_TEXT})
        return fields

    def _prepare(self, application: dict):
        fields = self.input_fields()
        row = {name: application.get(name) for name in fields}
        types = {name: pl.Float64 if kind is float else pl.String for name, kind in fields.items()}
        features, X = self._encode(pl.DataFrame([row], schema=types))
        return row, features, X

    def _encode(self, raw: pl.DataFrame):
        features, _ = build_features(apply_cleaning(raw, self.medians))
        return features, self.schema.transform(features)

    def _probabilities(self, X):
        probability = self.model.predict_proba(X)[:, 1]
        return self.calibrator.predict(probability) if self.calibrator else probability

    def score_many(self, applications: pl.DataFrame):
        """Probabilities for many applications, prepared exactly like a single one."""
        raw = applications.select(
            pl.col(name).cast(pl.Float64 if kind is float else pl.String)
            for name, kind in self.input_fields().items()
        )
        return self._probabilities(self._encode(raw)[1])

    def explain(self, application: dict) -> dict:
        row, features, X = self._prepare(application)
        return top_factors(self.model, self.schema, X, features, row)

    def score(self, application: dict) -> dict:
        row, features, X = self._prepare(application)
        probability = self._probabilities(X)
        warnings = [
            f"Unrecognised value for {name}: {', '.join(values)}"
            for name, values in self.schema.unknown_categories(features).items()
        ]
        provided = sum(value is not None for value in row.values())
        if provided < len(row) / 2:
            warnings.append(f"Only {provided} of {len(row)} inputs were provided; treat the score with caution.")
        return {
            "probability_of_default": float(probability[0]),
            "calibrated": self.calibrator is not None,
            "warnings": warnings,
        }
