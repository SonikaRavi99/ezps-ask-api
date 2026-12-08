"""Helpers for golden query regression tests."""

from __future__ import annotations

import re
from pathlib import Path

# backend/tests -> repo root is parents[2]
REPO_ROOT = Path(__file__).resolve().parents[2]
GOLDEN_DIR = REPO_ROOT / "golden_queries"

# API guardrails allow only a single SELECT; exploratory scripts using UNION are manual-only.
GOLDEN_SKIP_GUARDRAIL_VALIDATE = frozenset(
    {
        "11_inspect_raid_status_integers.sql",
    }
)


def list_numbered_golden_sql() -> list[Path]:
    return sorted(GOLDEN_DIR.glob("[0-9][0-9]_*.sql"))


def _strip_sql_comments(sql: str) -> str:
    """Remove block and line comments so semicolons inside them do not break _strip_sql."""
    s = re.sub(r"/\*[\s\S]*?\*/", "", sql)
    s = re.sub(r"--[^\n]*", "", s)
    return s


def prepare_golden_sql_for_guardrails(sql: str, *, organization_id: int = 1) -> str:
    """
    Golden files use DECLARE @OrganizationID and optional @ProjectID / @CustomerID.
    The app's guardrails require a literal tenant id in the AST; substitute variables
    so the same checks apply to checked-in goldens.
    """
    s = sql
    # Remove DECLARE lines (single-statement style used in this repo).
    s = re.sub(r"DECLARE\s+@[A-Za-z0-9_]+\s+[^;]+;", "", s, flags=re.IGNORECASE)
    s = re.sub(r"@OrganizationID\b", str(organization_id), s, flags=re.IGNORECASE)
    s = re.sub(r"@CustomerID\b", "NULL", s, flags=re.IGNORECASE)
    # Default project filter for single-project drill-down goldens
    s = re.sub(r"@ProjectID\b", "1", s, flags=re.IGNORECASE)
    s = re.sub(r"@ProjectName\b", "N'ExampleProject'", s, flags=re.IGNORECASE)
    s = _strip_sql_comments(s)
    return s.strip()


def read_intent_comment(sql: str) -> str | None:
    m = re.search(r"Intent\s*(?:\([^)]*\))?\s*:\s*([^\n*]+)", sql, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return None
