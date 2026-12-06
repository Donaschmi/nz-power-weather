"""What moves daily prices? A regression of log price on its drivers, per island.

Each coefficient is the change in log price for a one-standard-deviation
change in that driver, holding the others fixed, so they can be compared
with each other. ``pct_effect`` = exp(coef) - 1 is the same thing as a
percentage. Standard errors are Newey-West (HAC, 7 lags), because daily
prices and weather are autocorrelated and plain OLS errors would be too small.

This describes association in the sample, not causation: storage, for
example, is itself the result of past rain and past generation decisions.

Demand is left out on purpose. Cold weather raises prices mostly by raising
demand, so holding demand fixed would hide that path and leave temperature
and the weekend dummy with misleading signs. Demand also responds to price
(large industrial users cut back when prices are high).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

DRIVERS = {
    "storage_anomaly_pct": "Hydro storage vs normal for the date",
    "catchment_precip_28d_mm": "Rain over hydro catchments, past 4 weeks",
    "wind_100m_ms": "Wind at the wind farms",
    "load_temperature_c": "Temperature at the load centres",
    "is_weekend": "Weekend",
    "is_public_holiday": "Public holiday",
}
HAC_LAGS = 7


def newey_west(x: np.ndarray, resid: np.ndarray, lags: int) -> np.ndarray:
    n = len(resid)
    xu = x * resid[:, None]
    s = xu.T @ xu
    for lag in range(1, lags + 1):
        w = 1 - lag / (lags + 1)
        g = xu[lag:].T @ xu[:-lag]
        s += w * (g + g.T)
    bread = np.linalg.inv(x.T @ x)
    return bread @ s @ bread * n / (n - x.shape[1])


OUTPUT_SCHEMA = {
    "island": "varchar",
    "driver": "varchar",
    "description": "varchar",
    "coef": "double",
    "std_err": "double",
    "t_stat": "double",
    "pct_effect": "double",
    "pct_effect_low": "double",
    "pct_effect_high": "double",
    "unit": "varchar",
    "n_days": "bigint",
    "r_squared": "double",
    "first_date": "date",
    "last_date": "date",
}


def drivers_for(df: pd.DataFrame) -> pd.DataFrame:
    cols = list(DRIVERS)
    d = df.dropna(subset=cols + ["avg_price_nzd_mwh"]).sort_values("trading_date")
    if len(d) < 60:
        return pd.DataFrame()
    x = d[cols].astype(float)
    binary = ["is_weekend", "is_public_holiday"]
    cont = [c for c in cols if c not in binary]
    x[cont] = (x[cont] - x[cont].mean()) / x[cont].std().replace(0, 1)
    # month dummies absorb the seasonal cycle, so the drivers explain deviations from it
    months = pd.get_dummies(d["month"].astype(int), prefix="m", drop_first=True).astype(float)
    xm = pd.concat([x, months], axis=1)
    xm.insert(0, "intercept", 1.0)
    xa = xm.to_numpy()
    y = np.log(d["avg_price_nzd_mwh"].clip(lower=1)).to_numpy()
    beta, *_ = np.linalg.lstsq(xa, y, rcond=None)
    resid = y - xa @ beta
    se = np.sqrt(np.diag(newey_west(xa, resid, HAC_LAGS)))
    r2 = 1 - resid.var() / y.var()
    k = len(cols) + 1
    out = pd.DataFrame(
        {
            "driver": cols,
            "description": [DRIVERS[c] for c in cols],
            "coef": beta[1:k],
            "std_err": se[1:k],
        }
    )
    out["t_stat"] = out["coef"] / out["std_err"]
    out["pct_effect"] = np.exp(out["coef"]) - 1
    out["pct_effect_low"] = np.exp(out["coef"] - 1.96 * out["std_err"]) - 1
    out["pct_effect_high"] = np.exp(out["coef"] + 1.96 * out["std_err"]) - 1
    out["unit"] = ["1 SD" if c in cont else "yes vs no" for c in cols]
    out["n_days"] = len(d)
    out["r_squared"] = r2
    out["first_date"] = d["trading_date"].min()
    out["last_date"] = d["trading_date"].max()
    return out


def empty_relation(session, schema: dict[str, str]):
    """A typed, zero-row relation: pandas cannot express an empty DATE column."""
    cols = ", ".join(f"null::{t} as {c}" for c, t in schema.items())
    return session.sql(f"select {cols} where false")


def model(dbt, session):
    dbt.config(materialized="table")
    daily = dbt.ref("mart_daily_market").df()
    for c in ("is_weekend", "is_public_holiday"):
        daily[c] = daily[c].astype(float)
    frames = []
    for island, g in daily.groupby("island"):
        res = drivers_for(g)
        if not res.empty:
            res.insert(0, "island", island)
            frames.append(res)
    if not frames:
        # Under 60 complete days: keep the full schema so the site and dashboard still read it.
        return empty_relation(session, OUTPUT_SCHEMA)
    return pd.concat(frames, ignore_index=True)
