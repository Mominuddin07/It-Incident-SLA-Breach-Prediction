"""Shared preprocessing and data-splitting for model training."""

from __future__ import annotations

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from incidentiq import config
from incidentiq.features import build_features as bf

SNAPSHOTS = {
    "creation": (bf.CREATION_CATEGORICAL, bf.CREATION_NUMERIC),
    "inflight": (bf.INFLIGHT_CATEGORICAL, bf.INFLIGHT_NUMERIC),
}


def preprocessor(categorical: list[str], numeric: list[str], scale: bool) -> ColumnTransformer:
    num_steps = [("impute", SimpleImputer(strategy="median"))]
    if scale:
        num_steps.append(("scale", StandardScaler()))
    return ColumnTransformer(
        [
            (
                "cat",
                Pipeline([
                    ("impute", SimpleImputer(strategy="constant", fill_value="Unknown")),
                    ("onehot", OneHotEncoder(handle_unknown="infrequent_if_exist",
                                             min_frequency=20, sparse_output=True)),
                ]),
                categorical,
            ),
            ("num", Pipeline(num_steps), numeric),
        ]
    )


def load_snapshot(name: str) -> pd.DataFrame:
    return pd.read_parquet(config.PROCESSED_DIR / f"features_{name}.parquet")


def train_val_test(df: pd.DataFrame, val_frac: float = 0.15):
    """Time-ordered split: train | validation (latest slice of train period) | test."""
    train_full, test = bf.time_split(df)
    train_full = train_full.sort_values("opened_at")
    cut = int(len(train_full) * (1 - val_frac))
    return train_full.iloc[:cut], train_full.iloc[cut:], test
