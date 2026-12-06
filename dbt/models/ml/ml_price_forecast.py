"""Next-day average spot price per island, scored against naive baselines.

A dbt Python model: dbt-duckdb runs it in-process and stores the returned
DataFrame as a table, so it sits in the lineage graph like any SQL model.

Method
------
* Target: log of the day's average benchmark price (prices are skewed; the
  log makes a $50 error at $500 count like a $5 error at $50).
* Model: ordinary least squares with a small ridge penalty, on yesterday's
  price, the past-week mean, the day's weather, four weeks of catchment rain,
  day of week, month and public holidays.
* Walk-forward evaluation: for each month after the first year, the model is
  fitted only on days before that month and then predicts every day in it.
  No day is ever predicted by a model that saw it.
* Baselines, scored on exactly the same days:
  - naive: tomorrow = today (yesterday's price for the target day),
  - seasonal naive: tomorrow = the same weekday last week.
* The last row per island is tomorrow, predicted from the live weather forecast.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

NUMERIC = [
    "log_price_lag1",
    "log_price_mean7",
    "load_temperature_c",
    "wind_100m_ms",
    "shortwave_w_m2",
    "catchment_precip_28d_mm",
]
MIN_TRAIN_DAYS = 365
RIDGE = 1.0


def design(df: pd.DataFrame, means: pd.Series | None = None, stds: pd.Series | None = None):
    """Standardised numeric features plus day-of-week, month and holiday dummies."""
    x = df[NUMERIC].astype(float)
    if means is None:
        means, stds = x.mean(), x.std().replace(0, 1)
    x = (x - means) / stds
    dow = pd.get_dummies(df["day_of_week"].astype(int), prefix="dow").reindex(
        columns=[f"dow_{i}" for i in range(1, 7)], fill_value=0
    )
    month = pd.get_dummies(df["month"].astype(int), prefix="m").reindex(
        columns=[f"m_{i}" for i in range(2, 13)], fill_value=0
    )
    out = pd.concat([x, dow, month, df[["is_public_holiday"]]], axis=1).astype(float)
    out.insert(0, "intercept", 1.0)
    return out.to_numpy(), means, stds


def fit(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    penalty = RIDGE * np.eye(x.shape[1])
    penalty[0, 0] = 0  # never shrink the intercept
    return np.linalg.solve(x.T @ x + penalty, x.T @ y)


def walk_forward(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values("target_date").reset_index(drop=True)
    df["log_price_lag1"] = np.log(df["price_lag1"].clip(lower=1))
    df["log_price_mean7"] = np.log(df["price_mean7"].clip(lower=1))
    usable = df.dropna(subset=NUMERIC).copy()
    usable["month_start"] = usable["target_date"].dt.to_period("M").dt.to_timestamp()
    first_test = usable["target_date"].min() + pd.Timedelta(days=MIN_TRAIN_DAYS)

    preds = []
    for month_start in sorted(usable.loc[usable["target_date"] >= first_test, "month_start"].unique()):
        train = usable[(usable["target_date"] < month_start) & usable["actual_price_nzd_mwh"].notna()]
        test = usable[usable["month_start"] == month_start]
        if len(train) < MIN_TRAIN_DAYS or test.empty:
            continue
        x_train, means, stds = design(train)
        beta = fit(x_train, np.log(train["actual_price_nzd_mwh"].clip(lower=1)).to_numpy())
        x_test, _, _ = design(test, means, stds)
        out = test[["island", "target_date", "actual_price_nzd_mwh", "price_lag1", "price_lag7"]].copy()
        out["pred_model"] = np.exp(x_test @ beta)
        out["train_days"] = len(train)
        preds.append(out)

    if not preds:
        return pd.DataFrame()
    result = pd.concat(preds, ignore_index=True)
    return result.rename(columns={"price_lag1": "pred_naive", "price_lag7": "pred_seasonal_naive"})


def empty_relation(session, schema: dict[str, str]):
    """A typed, zero-row relation: pandas cannot express an empty DATE column."""
    cols = ", ".join(f"null::{t} as {c}" for c, t in schema.items())
    return session.sql(f"select {cols} where false")


def model(dbt, session):
    dbt.config(materialized="table")
    features = dbt.ref("int_forecast__features").df()
    features["target_date"] = pd.to_datetime(features["target_date"])
    features["is_public_holiday"] = features["is_public_holiday"].astype(float)

    frames = [walk_forward(g) for _, g in features.groupby("island")]
    frames = [f for f in frames if not f.empty]
    schema = {
        "island": "varchar",
        "target_date": "date",
        "actual_price_nzd_mwh": "double",
        "pred_model": "double",
        "pred_naive": "double",
        "pred_seasonal_naive": "double",
        "train_days": "bigint",
        "is_future": "boolean",
    }
    columns = list(schema)
    if not frames:
        # Too little history for a first test month: keep the schema so downstream models still build.
        return empty_relation(session, schema)
    out = pd.concat(frames, ignore_index=True)
    last_actual = out.loc[out["actual_price_nzd_mwh"].notna(), "target_date"].max()
    out["is_future"] = out["target_date"] > last_actual
    out["target_date"] = out["target_date"].dt.date
    return out[columns]
