"""Employee resolve helpers (no database)."""

from __future__ import annotations

from app.employee_resolve import resolve_employee_id
from app.settings import Settings


def test_resolve_empty_returns_empty() -> None:
    s = Settings(mssql_database="unused")
    assert resolve_employee_id(s, "") == []
    assert resolve_employee_id(s, "   ") == []
