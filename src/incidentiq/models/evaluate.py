"""Metric helpers shared by both model families."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    median_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)


def best_f1_threshold(y_true, proba) -> float:
    """Threshold that maximises F1 - chosen on validation data only."""
    grid = np.linspace(0.05, 0.95, 91)
    scores = [f1_score(y_true, proba >= t, zero_division=0) for t in grid]
    return float(grid[int(np.argmax(scores))])


def classification_metrics(y_true, proba, threshold: float) -> dict:
    pred = proba >= threshold
    tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[False, True]).ravel()
    return {
        "roc_auc": float(roc_auc_score(y_true, proba)),
        "pr_auc": float(average_precision_score(y_true, proba)),
        "precision": float(precision_score(y_true, pred, zero_division=0)),
        "recall": float(recall_score(y_true, pred, zero_division=0)),
        "f1": float(f1_score(y_true, pred, zero_division=0)),
        "accuracy": float((pred == y_true).mean()),
        "threshold": threshold,
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "positive_rate": float(np.mean(y_true)),
    }


def regression_metrics(y_true_hours, pred_hours) -> dict:
    y = np.asarray(y_true_hours, dtype=float)
    p = np.clip(np.asarray(pred_hours, dtype=float), 0, None)
    return {
        "mae_hours": float(mean_absolute_error(y, p)),
        "median_ae_hours": float(median_absolute_error(y, p)),
        "rmse_hours": float(np.sqrt(mean_squared_error(y, p))),
        "r2_hours": float(r2_score(y, p)),
        "r2_log": float(r2_score(np.log1p(y), np.log1p(p))),
    }
