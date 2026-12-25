"""Record what "normal" looks like for the model in use, from its test applications."""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import polars as pl

from creditmind.data.ingestion.loader import load_csv
from creditmind.decision.assessment import DEFAULT_MODEL, model_version
from creditmind.models.default_prediction.baseline import TARGET
from creditmind.models.default_prediction.splits import four_way_split
from creditmind.monitoring.drift import build_reference
from creditmind.scoring.service import ScoringService


def main():
    service = ScoringService.load_bundle(DEFAULT_MODEL)
    cleaned = pl.read_parquet(PROJECT_ROOT / "data" / "processed" / "application_train_features.parquet",
                              columns=["SK_ID_CURR", TARGET])
    # applications the model never learned from
    test_ids = cleaned["SK_ID_CURR"].gather(four_way_split(cleaned[TARGET].to_numpy())["test"])
    raw = load_csv("application_train.csv").filter(pl.col("SK_ID_CURR").is_in(test_ids.implode()))

    reference = build_reference(raw.to_dicts(), service.score_many(raw),
                                service.input_fields(), model_version(DEFAULT_MODEL))
    out = DEFAULT_MODEL / "monitoring_reference.json"
    out.write_text(json.dumps(reference), encoding="utf-8")
    print(f"Saved {len(reference['fields'])} field profiles from {reference['applications']:,} "
          f"applications -> {out.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
