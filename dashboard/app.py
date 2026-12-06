"""Local exploration dashboard over the DuckDB marts.

    streamlit run dashboard/app.py

Opens the warehouse read-only, so it can run while Airflow is idle. (DuckDB
blocks readers while another process holds the write lock, so close it
during a backfill.)
"""

from __future__ import annotations

import os

import altair as alt
import duckdb
import pandas as pd
import streamlit as st

DB = os.environ.get("NZPOWER_DUCKDB_PATH", "data/warehouse.duckdb")
ISLANDS = {"NI": "North Island (Otahuhu)", "SI": "South Island (Benmore)"}
DRIVERS = {
    "wind_100m_ms": "Wind at the wind farms (m/s)",
    "load_temperature_c": "Temperature in the cities (°C)",
    "catchment_precip_28d_mm": "Catchment rain, past 4 weeks (mm)",
    "storage_anomaly_pct": "Hydro storage vs normal",
    "demand_gwh": "Grid demand (GWh/day)",
}

st.set_page_config(page_title="NZ power prices vs weather", layout="wide")


@st.cache_data(ttl=600)
def query(sql: str) -> pd.DataFrame:
    with duckdb.connect(DB, read_only=True) as con:
        return con.execute(sql).df()


st.title("NZ power prices vs weather")
island = st.sidebar.radio("Island", list(ISLANDS), format_func=ISLANDS.get)
daily = query(f"select * from marts.mart_daily_market where island = '{island}' order by trading_date")
if daily.empty:
    st.warning("The marts are empty. Load data (`make backfill`) and run `make dbt` first.")
    st.stop()

start, end = st.sidebar.date_input(
    "Dates",
    (daily.trading_date.min(), daily.trading_date.max()),
    daily.trading_date.min(),
    daily.trading_date.max(),
)
daily = daily[(daily.trading_date >= pd.Timestamp(start)) & (daily.trading_date <= pd.Timestamp(end))]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Average price", f"${daily.avg_price_nzd_mwh.mean():,.0f}/MWh")
c2.metric("Highest day", f"${daily.avg_price_nzd_mwh.max():,.0f}/MWh")
c3.metric("Spike half-hours", f"{int(daily.spike_periods.sum()):,}")
c4.metric("Days", f"{len(daily):,}")

tab_explore, tab_time, tab_heat, tab_model, tab_nodes = st.tabs(
    ["Price vs weather", "Time series", "Seasonal heatmap", "Forecast and drivers", "Nodes"]
)

with tab_explore:
    driver = st.selectbox("Driver", list(DRIVERS), format_func=DRIVERS.get)
    data = daily.dropna(subset=[driver, "avg_price_nzd_mwh"])
    chart = (
        alt.Chart(data)
        .mark_circle(size=28, opacity=0.5)
        .encode(
            x=alt.X(driver, title=DRIVERS[driver]),
            y=alt.Y("avg_price_nzd_mwh", title="Daily average price ($/MWh)", scale=alt.Scale(type="log")),
            color=alt.Color("season", scale=alt.Scale(domain=["summer", "autumn", "winter", "spring"])),
            tooltip=["trading_date", "avg_price_nzd_mwh", driver, "season"],
        )
        .properties(height=420)
    )
    st.altair_chart(chart, width="stretch")

with tab_time:
    melted = daily.melt("trading_date", ["avg_price_nzd_mwh", "max_price_nzd_mwh"], "measure", "price")
    st.altair_chart(
        alt.Chart(melted)
        .mark_line()
        .encode(x="trading_date:T", y=alt.Y("price", title="$/MWh"), color="measure"),
        width="stretch",
    )
    st.altair_chart(
        alt.Chart(daily.dropna(subset=["storage_anomaly_pct"]))
        .mark_line()
        .encode(
            x="trading_date:T",
            y=alt.Y("storage_anomaly_pct", title="Storage vs normal", axis=alt.Axis(format="%")),
        ),
        width="stretch",
    )

with tab_heat:
    heat = query(f"select * from marts.mart_seasonal_heatmap where island = '{island}'")
    st.altair_chart(
        alt.Chart(heat)
        .mark_rect()
        .encode(
            x=alt.X("hour_nz:O", title="Hour (NZ time)"),
            y=alt.Y("month:O", title="Month"),
            color=alt.Color("avg_price_nzd_mwh", title="$/MWh", scale=alt.Scale(scheme="blues")),
            tooltip=["month", "hour_nz", "avg_price_nzd_mwh", "spike_share"],
        )
        .properties(height=360),
        width="stretch",
    )

with tab_model:
    st.subheader("Forecast scores")
    st.dataframe(
        query(f"select * from marts.mart_forecast_scores where island = '{island}' order by period, method")
    )
    st.subheader("Price drivers")
    st.dataframe(
        query(
            f"select driver, description, pct_effect, pct_effect_low, pct_effect_high, n_days, r_squared from marts.ml_price_drivers where island = '{island}'"
        )
    )
    st.subheader("Regimes")
    st.dataframe(
        query(f"select * from marts.mart_regime_summary where island = '{island}' order by sort_key")
    )

with tab_nodes:
    nodes = query("select * from marts.mart_node_prices_monthly order by month desc, poc")
    st.map(
        nodes.drop_duplicates("poc").rename(columns={"latitude": "lat", "longitude": "lon"})[["lat", "lon"]]
    )
    st.dataframe(nodes, width="stretch")
