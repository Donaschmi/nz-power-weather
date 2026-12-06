from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES


@pytest.fixture
def con(tmp_path, monkeypatch):
    """A fresh warehouse file per test."""
    monkeypatch.setenv("NZPOWER_DUCKDB_PATH", str(tmp_path / "test.duckdb"))
    from nzpower.warehouse import connect

    with connect() as c:
        yield c
