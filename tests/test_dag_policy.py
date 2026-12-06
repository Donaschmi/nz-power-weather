"""Lessons from the first project, enforced on every DAG file.

These read the DAG files with ``ast`` instead of importing them, so the test
needs no Airflow install and runs in the same quick unit-test job.
"""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
DAGS = sorted((ROOT / "dags").glob("nzpower_*.py"))


def _dag_kwargs(path: Path) -> dict[str, ast.expr]:
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "dag":
            return {kw.arg: kw.value for kw in node.keywords}
    raise AssertionError(f"no @dag(...) in {path.name}")


def test_there_are_dags():
    assert len(DAGS) == 5


@pytest.mark.parametrize("path", DAGS, ids=lambda p: p.stem)
def test_catchup_is_off(path):
    kw = _dag_kwargs(path)
    assert isinstance(kw.get("catchup"), ast.Constant) and kw["catchup"].value is False


@pytest.mark.parametrize("path", DAGS, ids=lambda p: p.stem)
def test_concurrency_is_capped(path):
    kw = _dag_kwargs(path)
    assert isinstance(kw.get("max_active_runs"), ast.Constant) and kw["max_active_runs"].value <= 2


def test_every_airflow_service_mounts_logs():
    compose = (ROOT / "docker-compose.yaml").read_text()
    shared = compose.split("services:")[0]
    assert "./logs:/opt/airflow/logs" in shared  # in x-airflow-common, which every Airflow service uses
    assert compose.count("<<: *airflow-common") == 4


def test_env_example_defaults_to_the_image_uid():
    assert "AIRFLOW_UID=50000" in (ROOT / ".env.example").read_text()
