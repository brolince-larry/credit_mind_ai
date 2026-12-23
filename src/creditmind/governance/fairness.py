"""Error rates per applicant group."""
import numpy as np
import pandas as pd


def top_share(scores, share: float) -> np.ndarray:
    """Flag exactly this share of applicants, highest scores first."""
    flagged = np.zeros(len(scores), dtype=bool)
    order = np.argsort(-np.asarray(scores), kind="stable")
    flagged[order[: round(len(scores) * share)]] = True
    return flagged


def group_metrics(y, flagged, groups, min_size=100) -> pd.DataFrame:
    y, flagged = np.asarray(y).astype(bool), np.asarray(flagged).astype(bool)
    groups = np.asarray(groups)

    def rate(values):
        return float(values.mean()) if len(values) else np.nan

    rows = []
    for group in sorted(set(groups.tolist())):
        mask = groups == group
        if mask.sum() < min_size:
            continue  # too few people for a meaningful rate
        rows.append({
            "group": group,
            "applicants": int(mask.sum()),
            "default_rate": rate(y[mask]),
            "flagged_rate": rate(flagged[mask]),
            "false_positive_rate": rate(flagged[mask & ~y]),
            "false_negative_rate": rate(~flagged[mask & y]),
        })
    return pd.DataFrame(rows)
