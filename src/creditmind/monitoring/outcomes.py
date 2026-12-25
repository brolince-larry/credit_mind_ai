"""Were the predictions right? Only approved loans can ever have an outcome.

That biases the picture: nothing is learnt about applicants who were refused.
"""
import numpy as np
from sklearn.metrics import roc_auc_score

BANDS = (("Under 5%", 0.0, 0.05), ("5% to 10%", 0.05, 0.10), ("10% to 20%", 0.10, 0.20), ("20% and over", 0.20, 1.01))
# "late" counts as trouble, matching what the model was trained to predict
BAD = ("late", "defaulted")
MIN_FOR_AUC, MIN_BAD = 300, 30


def summarise(records: list[dict]) -> dict:
    """records are {"probability": float | None, "outcome": str}."""
    scored = [r for r in records if r["probability"] is not None]
    bands = []
    for label, low, high in BANDS:
        rows = [r for r in scored if low <= r["probability"] < high]
        bands.append({
            "band": label, "loans": len(rows), "bad": sum(r["outcome"] in BAD for r in rows),
            "predicted": float(np.mean([r["probability"] for r in rows])) if rows else None,
        })
    y = np.array([r["outcome"] in BAD for r in scored])
    # with few loans or few bad ones, the figure would mostly be luck
    enough = len(y) >= MIN_FOR_AUC and MIN_BAD <= y.sum() <= len(y) - MIN_BAD
    return {
        "loans": len(records),
        "bands": bands,
        "auc": float(roc_auc_score(y, [r["probability"] for r in scored])) if enough else None,
        "needed_for_auc": {"loans": MIN_FOR_AUC, "bad": MIN_BAD},
    }
