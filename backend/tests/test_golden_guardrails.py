"""Regression: golden T-SQL files satisfy app guardrails (tenant literal, SELECT-only)."""

from __future__ import annotations

import pytest

from app.guardrails import FORBIDDEN, validate_sql_guardrails

from .golden_fixtures import (
    GOLDEN_DIR,
    GOLDEN_SKIP_GUARDRAIL_VALIDATE,
    list_numbered_golden_sql,
    prepare_golden_sql_for_guardrails,
    read_intent_comment,
)


@pytest.mark.parametrize(
    "path",
    list_numbered_golden_sql(),
    ids=lambda p: p.name,
)
def test_golden_file_has_intent_comment(path) -> None:
    text = path.read_text(encoding="utf-8")
    assert read_intent_comment(text), f"{path.name}: add an `Intent:` line in the header comment"


@pytest.mark.parametrize(
    "path",
    [p for p in list_numbered_golden_sql() if p.name not in GOLDEN_SKIP_GUARDRAIL_VALIDATE],
    ids=lambda p: p.name,
)
def test_golden_sql_passes_guardrails(path) -> None:
    raw = path.read_text(encoding="utf-8")
    prepared = prepare_golden_sql_for_guardrails(raw, organization_id=1)
    assert not FORBIDDEN.search(prepared), f"{path.name}: forbidden keyword in prepared SQL"
    validate_sql_guardrails(prepared, organization_id=1)


def test_golden_directory_exists() -> None:
    assert GOLDEN_DIR.is_dir(), f"Expected {GOLDEN_DIR}"
