"""Save cleaning medians and check raw-row scoring against the training data."""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import numpy as np
import polars as pl

from creditmind.data.ingestion.loader import load_csv
from creditmind.data.transformation.cleaner import fit_medians
from creditmind.scoring.service import ScoringService


def main():
    raw = load_csv("application_train.csv")
    models_dir = PROJECT_ROOT / "models"
    (models_dir / "cleaning_medians.json").write_text(
        json.dumps(fit_medians(raw), indent=1), encoding="utf-8"
    )

    service = ScoringService.load(models_dir)
    stored = pl.read_parquet(PROJECT_ROOT / "data" / "processed" / "application_train_features.parquet")
    sample = stored.sample(n=200, seed=7)
    expected = service.model.predict_proba(service.schema.transform(sample))[:, 1]

    rows = {r["SK_ID_CURR"]: r for r in raw.filter(
        pl.col("SK_ID_CURR").is_in(sample["SK_ID_CURR"].to_list())
    ).iter_rows(named=True)}
    actual = [service.score(rows[i])["probability_of_default"] for i in sample["SK_ID_CURR"]]

    worst = float(np.max(np.abs(np.array(actual) - expected)))
    print(f"200 raw applications scored one at a time. Largest difference: {worst:.2e}")
    if worst > 1e-9:
        raise SystemExit("Raw scoring does not match training preparation.")
    example = sample["SK_ID_CURR"][0]
    print(f"Example applicant {example}: {service.score(rows[example])}")


if __name__ == "__main__":
    main()
