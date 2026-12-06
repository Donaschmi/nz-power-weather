.PHONY: install test lint backfill recent up down backfill-airflow

install:  ## local dev environment
	pip install -e ".[dev,dashboard]"

test:
	pytest -q

lint:
	ruff check . && ruff format --check .

backfill:  ## load history without Airflow (2020 onwards, about 30 minutes)
	python -m nzpower backfill

recent:  ## last two weeks of prices and weather
	python -m nzpower recent

.env:
	cp .env.example .env

up: .env  ## start Airflow on http://localhost:8080
	docker compose up -d --build

down:
	docker compose down

# Queue the monthly history as Airflow backfill runs, two at a time.
TO_DATE ?= $(shell date +%Y-%m-08)
backfill-airflow:
	docker compose exec airflow-scheduler airflow backfill create \
	  --dag-id nzpower_history_monthly --from-date 2020-02-01 --to-date $(TO_DATE) \
	  --max-active-runs 2 --reprocess-behavior completed
