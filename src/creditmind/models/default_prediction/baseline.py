"""Baseline LightGBM credit default prediction model."""

import numpy as np
import polars as pl
import lightgbm as lgb
import re

from sklearn.model_selection import train_test_split
from sklearn.metrics import roc_auc_score, roc_curve

ID_COLUMN = "SK_ID_CURR"
TARGET = "TARGET"


def ks_statistic(y_true, y_prob):
    fpr, tpr, _ = roc_curve(y_true, y_prob)
    return float(np.max(tpr - fpr))


def prepare_xy(df):
    string_cols = [
        col for col, dtype in zip(df.columns, df.dtypes)
        if dtype == pl.String
    ]

    if string_cols:
        df = df.to_dummies(columns=string_cols)

    y = df[TARGET].to_numpy()
    X = df.drop([ID_COLUMN, TARGET]).to_pandas()

    safe_names = [
    re.sub(r"[^A-Za-z0-9_]", "_", str(name))
    for name in X.columns
  ]

# Ensure every feature name is unique.
    X.columns = [
    f"{name}_{i}"
    for i, name in enumerate(safe_names)
    ]

    return X, y

def fit_lgbm(X_train, y_train, X_stop, y_stop, random_state=42, monotone_constraints=None):
    """One set of hyperparameters shared by every training script."""
    model = lgb.LGBMClassifier(
        objective="binary",
        n_estimators=500,
        learning_rate=0.05,
        num_leaves=31,
        max_bin=127,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=random_state,
        n_jobs=2,
        verbosity=-1
    )
    if monotone_constraints is not None:
        model.set_params(monotone_constraints=monotone_constraints, monotone_constraints_method="intermediate")

    model.fit(
        X_train,
        y_train,
        eval_X=X_stop,
        eval_y=y_stop,
        eval_metric="auc",
        callbacks=[
            lgb.early_stopping(50),
            lgb.log_evaluation(50)
        ]
    )

    return model


def train_baseline(df, random_state=42):
    X, y = prepare_xy(df)

    X_train, X_valid, y_train, y_valid = train_test_split(
        X,
        y,
        test_size=0.2,
        random_state=random_state,
        stratify=y
    )

    model = fit_lgbm(X_train, y_train, X_valid, y_valid, random_state)

    probabilities = model.predict_proba(X_valid)[:, 1]

    metrics = {
        "valid_auc": roc_auc_score(y_valid, probabilities),
        "valid_ks": ks_statistic(y_valid, probabilities),
        "n_features": X.shape[1],
        "n_train": len(X_train),
        "n_valid": len(X_valid),
        "best_iteration": model.best_iteration_
    }

    return model, metrics
