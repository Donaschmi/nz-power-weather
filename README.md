# NZ power prices vs weather

How do wind, rain, temperature and demand move New Zealand wholesale
electricity prices, by island and by season? Do calm, cold, dry weeks
really bring price spikes?

This repo answers that with a small, production-shaped data pipeline:
Python extract and load into DuckDB, orchestrated by Airflow 3, modelled
with dbt, refreshed daily by GitHub Actions and published as a static site
and a Streamlit dashboard.

**Live site:** https://donaschmi.github.io/nz-power-weather/ (refreshed daily)

## Findings

Based on 29 million half-hourly prices at 257 nodes from January 2020 to
December 2026, with hydro storage to the end of 2025. Prices are in NZD per
MWh; "normal" means the average for that island and calendar month.

**Dry is what matters most.** Hydro storage below normal for the date is the
strongest single signal. Daily prices correlate with the storage anomaly at
−0.58 in the North Island and −0.62 in the South Island. In the drivers
regression (month effects removed), one standard deviation more storage
goes with prices about 43% lower in the North Island and 49% lower in the
South, holding wind, rain and temperature fixed. Demand is left out of the
regression because cold weather raises prices mostly through demand.

**Calm, cold, dry weeks are the expensive ones, but cold alone is not.**
Weeks are classed as calm (low wind at the wind farms), cold (low temperature
at the load centres) and dry (little rain over the hydro catchments in the
past four weeks), each at least half a standard deviation below normal for
the calendar month.

| Week type | NI weeks | NI price vs normal | SI weeks | SI price vs normal |
|---|---:|---:|---:|---:|
| none of the three | 122 | −22% | 115 | −18% |
| cold only | 46 | −13% | 53 | −33% |
| calm only | 49 | −1% | 47 | −7% |
| dry only | 44 | +26% | 45 | +20% |
| calm + dry | 28 | +29% | 28 | +36% |
| calm + cold + dry | 21 | +37% | 21 | +43% |

In calm, cold, dry weeks, 12% of North Island half hours were spikes above
$300, against 4% in weeks with none of the three.

**Wind and rain help at the margin.** One standard deviation more wind at
100 m goes with prices about 20% lower; one standard deviation more
catchment rain over the past four weeks, about 19–21% lower.

**August 2024 was the extreme.** The 20 highest-priced island days since
2020 all fall in 2–11 August 2024 apart from one, at $600–880 average for
the day. Storage then was about 50% below normal and wind was light. 2024
averaged $200 in the North Island, against $129 in 2023. The other dry
stretch, February to June 2021, ran at $240–280 a month in the South Island
with storage 30–40% below normal.

**Prices follow the evening peak.** The most expensive hour is 6 pm, highest
in May (North Island $267 on average), as demand rises into winter while
the lakes wait for the spring snowmelt.

**A simple next-day forecast does not beat "same as yesterday".** A ridge
regression on weather, storage and recent prices, retrained monthly and
tested walk-forward, has a mean absolute error of $30 in the North Island,
against $30 for yesterday's price and $53 for the same day last week. Daily
prices are persistent enough that yesterday is a strong baseline; the model
beats it only in 2022 and 2026 (by 4–16%).

## Architecture

```mermaid
flowchart LR
    subgraph sources[Sources]
        EMI[Electricity Authority EMI<br/>prices, generation, grid export,<br/>nodes, hydro storage]
        OM[Open-Meteo<br/>archive + forecast]
    end

    subgraph ingest[Extract and load: src/nzpower]
        PY[HTTP with retries<br/>partition overwrite / upsert]
    end

    subgraph wh[DuckDB warehouse]
        RAW[(raw)]
        STG[staging]
        INT[intermediate]
        MARTS[marts + ml]
        SNAP[snapshots]
    end

    subgraph orch[Airflow 3]
        D1[prices_daily]
        D2[weather_daily]
        D3[history_monthly]
        D4[hydro_weekly]
        D5[dbt_build<br/>asset-triggered]
    end

    EMI --> PY
    OM --> PY
    PY --> RAW
    RAW --> STG --> INT --> MARTS
    RAW --> SNAP
    D1 & D2 & D3 & D4 -. assets .-> D5
    D5 -. dbt build .-> STG
    MARTS --> SITE[Static site<br/>GitHub Pages]
    MARTS --> DASH[Streamlit dashboard]
```

The same code runs in two places:

- **Locally with Airflow.** Four ingestion DAGs write to the warehouse and
  publish Airflow assets. `nzpower_dbt_build` is scheduled on those assets,
  so dbt runs once new data has landed. All DuckDB writers share a one-slot
  pool, because DuckDB allows a single writer.
- **In GitHub Actions.** `publish.yml` runs daily. It restores the raw tables
  and snapshots from Parquet files on the `raw-data` release, loads the
  latest data, runs `dbt build` and source freshness, saves the state back,
  exports the marts to JSON and deploys the site. A failed run or a stale
  source opens a GitHub issue.

## Data

| Source | What | Grain | Lag |
|---|---|---|---|
| [EMI final prices](https://www.emi.ea.govt.nz/Wholesale/Datasets/DispatchAndPricing/FinalEnergyPrices) | spot price for every node | node × half hour | 1–2 days (interim first) |
| [EMI generation](https://www.emi.ea.govt.nz/Wholesale/Datasets/Generation/Generation_MD) | output by station and fuel | station × half hour | about 5 weeks |
| [EMI grid export](https://www.emi.ea.govt.nz/Wholesale/Datasets/Metered_data/Grid_export) | metered offtake, used as demand | node × half hour | about 5 weeks |
| [EMI network supply points](https://www.emi.ea.govt.nz/Wholesale/Datasets/MappingsAndGeospatial) | node location, island, region | node | as published |
| [EMI hydrological modelling dataset](https://www.emi.ea.govt.nz/Wholesale/Datasets/HydrologicalModellingDataset) | storage in each major hydro lake | lake × day | annual release |
| [Open-Meteo](https://open-meteo.com/) | temperature, wind at 10 m and 100 m, rain, solar radiation | 12 points × hour | archive about 5 days, plus forecast |

Weather is sampled at twelve points chosen for what they represent: five
load centres (Auckland, Hamilton, Wellington, Christchurch, Dunedin), three
wind regions (Manawatū, Taranaki, Southland) and four hydro catchments
(Waitaki, Clutha, Manapōuri, Waikato). Public holidays come from the
`holidays` package as a dbt seed.

## dbt project

```
staging/       one model per source: types, UTC timestamps, fuel codes cleaned
intermediate/  island demand and generation per half hour, weather features,
               daily hydro storage in GWh, node reference
marts/         fct_spot_prices (incremental), fct_market_half_hourly,
               mart_daily_market, weekly weather regimes, seasonal heatmap,
               node prices by month, dry-year comparison, price revisions
ml/            next-day price forecast (walk-forward ridge regression),
               price drivers regression, forecast scores against baselines
snapshots/     snap_final_prices and snap_nodes (SCD type 2)
```

Things worth knowing:

- **Trading periods.** EMI data is in NZ local trading periods (48 per day,
  46 or 50 on daylight saving days). Staging converts them to UTC with the
  `trading_period_start_utc` macro, so half hours never collide or vanish.
- **Incremental prices.** `fct_spot_prices` is about 250 nodes × 48 periods
  a day. It rebuilds only a lookback window (`lookback_days`, default 14),
  with delete+insert on node and date, so late revisions are picked up.
- **Price revisions.** Interim prices are replaced by final ones, and final
  prices are occasionally revised. `snap_final_prices` keeps that history
  for a rolling window, and `mart_price_revisions` reports what changed.
- **Node changes.** `snap_nodes` tracks node moves and renames over time.
- **Data quality.** Source freshness uses each table's own dates, failures
  are stored in the `test_failures` schema, and model logic has dbt unit
  tests. The Airflow DAGs and the publish workflow send an alert when a
  run fails or a source is stale.

## Running it

Requirements: Python 3.12, Docker for Airflow.

```bash
make install            # editable install with dev and dashboard extras
make test lint          # unit tests and ruff
```

**With Airflow** (Docker Compose, LocalExecutor):

```bash
make up                 # copies .env.example to .env, starts http://localhost:8080
make backfill-airflow   # triggers the monthly history DAG from 2020
make down
```

On Linux, set `AIRFLOW_UID` in `.env` to your own UID (`id -u`) so files in
`data/` and `logs/` are owned by you.

**Without Airflow:**

```bash
make backfill           # history from 2020, about 30 minutes
make recent             # last two weeks of prices and weather
make dbt                # dbt build: models, snapshots and tests
```

dbt reads `dbt/profiles.yml` from the repo, so run it from `dbt/` with
`--profiles-dir .`:

```bash
cd dbt
dbt build --profiles-dir .
dbt source freshness --profiles-dir .
```

The warehouse path defaults to `data/warehouse.duckdb`; set
`NZPOWER_DUCKDB_PATH` to use another file.

**Outputs:**

```bash
make docs               # dbt docs and lineage on http://localhost:8081
make dashboard          # Streamlit dashboard
make site               # export marts and preview the site on http://localhost:8000
```

## Repository layout

```
src/nzpower/      extract and load package and CLI (python -m nzpower --help)
dags/             Airflow 3 DAGs
dbt/              dbt project, profiles.yml, seeds, snapshots, tests
dashboard/        Streamlit app
site/             static site (plain JS and SVG)
.github/workflows ci.yml (lint, tests, real-data load, dbt build, DAG parse)
                  publish.yml (daily refresh and Pages deploy)
```

## Caveats

- Demand is metered grid offtake (grid export, GN/GD), so it excludes
  generation embedded in local networks, such as rooftop solar.
- Generation and grid export arrive about five weeks after month end. The
  latest weeks have prices and weather but not yet demand or fuel mix.
- Hydro storage comes from an annual release, so storage for the current
  year is not available. Analysis of dry years uses complete years only.
- Twelve weather points summarise whole regions. They are good enough to
  separate calm or wet weeks from windy or dry ones, not to model a single
  wind farm or catchment.
- The drivers regression shows associations, with Newey-West standard
  errors for autocorrelation. It is not a causal model.

## Licence

MIT. Market data © Electricity Authority, published under
[CC BY 4.0](https://www.emi.ea.govt.nz/Forms/Terms). Weather data by
[Open-Meteo](https://open-meteo.com/), CC BY 4.0.
