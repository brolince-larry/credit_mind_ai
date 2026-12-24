"""Write one dataset application as an API request: ... [SK_ID_CURR]"""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import polars as pl

from creditmind.data.ingestion.loader import load_csv
from creditmind.scoring.service import ScoringService


def main():
    service = ScoringService.load_bundle(PROJECT_ROOT / "models" / "candidates" / "without_gender_missing_kept")
    applications = load_csv("application_train.csv")
    wanted = int(sys.argv[1]) if len(sys.argv) > 1 else applications["SK_ID_CURR"][0]
    rows = applications.filter(pl.col("SK_ID_CURR") == wanted)
    if rows.is_empty():
        raise SystemExit(f"No application with SK_ID_CURR {wanted}")

    row = rows.row(0, named=True)
    request = {"SK_ID_CURR": wanted} | {name: row.get(name) for name in service.input_fields()}
    out = PROJECT_ROOT / "artifacts" / "example_request.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(request, indent=1), encoding="utf-8")
    print(f"Saved -> {out.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
