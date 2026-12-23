"""Raw loan application -> probability of default, the way training did it."""
import json
from pathlib import Path

import joblib
import polars as pl

from creditmind.data.transformation.cleaner import apply_cleaning
from creditmind.features.engineering import build_features
from creditmind.models.calibration.calibrator import Calibrator
from creditmind.models.default_prediction.schema import FeatureSchema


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

    def score(self, application: dict) -> dict:
        raw = pl.DataFrame([application])
        features, _ = build_features(apply_cleaning(raw, self.medians))
        X = self.schema.transform(features)
        probability = self.model.predict_proba(X)[:, 1]
        if self.calibrator:
            probability = self.calibrator.predict(probability)
        return {
            "probability_of_default": float(probability[0]),
            "calibrated": self.calibrator is not None,
            "warnings": [
                f"Unrecognised value for {name}: {', '.join(values)}"
                for name, values in self.schema.unknown_categories(features).items()
            ],
        }
