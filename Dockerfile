FROM apache/airflow:3.4.0-python3.12

# dbt gets its own virtualenv so its pins never fight Airflow's constraints.
# pandas and numpy are there for the dbt Python models (the forecasting layer).
# DuckDB is pinned to the same version in both environments: they share one
# warehouse file, and the file format must match.
ARG DUCKDB_VERSION=2.0.1
USER root
RUN python -m venv /opt/dbt-venv \
 && /opt/dbt-venv/bin/pip install --no-cache-dir \
      "dbt-duckdb==1.11.1" "duckdb==${DUCKDB_VERSION}" "pandas>=2.2" "numpy>=1.26" \
 && chown -R airflow:root /opt/dbt-venv
USER airflow

# The ingestion package (pure Python, no Airflow imports) installed into
# Airflow's own environment so DAG tasks can import it.
COPY --chown=airflow:root pyproject.toml /opt/nzpower/
COPY --chown=airflow:root src /opt/nzpower/src
RUN pip install --no-cache-dir "duckdb==${DUCKDB_VERSION}" /opt/nzpower
