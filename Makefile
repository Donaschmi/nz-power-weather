.PHONY: install test lint backfill recent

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
