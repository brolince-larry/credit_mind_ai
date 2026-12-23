"""Ranking and calibration quality."""
import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

from creditmind.models.default_prediction.baseline import ks_statistic


def reliability_table(y, probability, bins=10) -> pd.DataFrame:
    """Predicted vs observed default rate in equal-sized risk groups."""
    order = np.argsort(probability, kind="stable")
    rows = [
        {
            "applicants": len(idx),
            "mean_predicted": float(np.mean(np.asarray(probability)[idx])),
            "observed_default_rate": float(np.mean(np.asarray(y)[idx])),
        }
        for idx in np.array_split(order, bins)
    ]
    return pd.DataFrame(rows)


def expected_calibration_error(y, probability, bins=10) -> float:
    table = reliability_table(y, probability, bins)
    gap = (table["mean_predicted"] - table["observed_default_rate"]).abs()
    return float((gap * table["applicants"]).sum() / table["applicants"].sum())


def evaluate(y, probability) -> dict:
    return {
        "auc": float(roc_auc_score(y, probability)),
        "ks": ks_statistic(y, probability),
        "brier": float(brier_score_loss(y, probability)),
        "log_loss": float(log_loss(y, probability)),
        "calibration_error": expected_calibration_error(y, probability),
    }
