"""
Optional integration: execute each golden SQL against the configured SQL Server.

Set EZPS_RUN_GOLDEN_DB=1 and valid MSSQL_* in the environment (e.g. backend/.env).
"""

from __future__ import annotations

import os

import pytest

from app.db import run_query
from app.settings import Settings

from .golden_fixtures import list_numbered_golden_sql


def _integration_enabled() -> bool:
    return os.environ.get("EZPS_RUN_GOLDEN_DB", "").strip().lower() in ("1", "true", "yes")


pytestmark = pytest.mark.integration


@pytest.fixture()
def settings() -> Settings:
    s = Settings()
    if not s.mssql_database:
        pytest.skip("MSSQL_DATABASE is not set")
    return s


@pytest.mark.parametrize(
    "path",
    list_numbered_golden_sql(),
    ids=lambda p: p.name,
)
def test_golden_executes_on_database(settings: Settings, path) -> None:
    if not _integration_enabled():
        pytest.skip("Set EZPS_RUN_GOLDEN_DB=1 to run golden SQL against MSSQL")
    sql = path.read_text(encoding="utf-8")
    cols, rows = run_query(settings, sql, max_rows=20)
    assert cols is not None
    assert isinstance(rows, list)
