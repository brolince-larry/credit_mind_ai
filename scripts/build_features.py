import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import polars as pl
from creditmind.features.engineering import build_features


def main():
    print("================================")
    print("      BUILDING FEATURES")
    print("================================")

    in_path = PROJECT_ROOT / "data" / "processed" / "application_train_clean.parquet"
    df = pl.read_parquet(in_path)
    print(f"\nLoaded: {df.height:,} rows x {df.width} cols")

    df, new_feats = build_features(df)
    print(f"Added {len(new_feats)} features:")
    for f in new_feats:
        print(f"  - {f}")

    out_path = PROJECT_ROOT / "data" / "processed" / "application_train_features.parquet"
    df.write_parquet(out_path)
    print(f"\nSaved -> {out_path.relative_to(PROJECT_ROOT)}")
    print(f"Final shape: {df.height:,} x {df.width}")


if __name__ == "__main__":
    main()