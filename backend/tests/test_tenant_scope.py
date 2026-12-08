"""Tenant scope helpers for governance test deployments."""

from __future__ import annotations

import pytest

from app.settings import Settings
from app.tenant_scope import enforce_ask_organization_allowed, parse_allowed_organization_ids


def test_parse_allowed_empty_means_no_restriction() -> None:
    s = Settings(ask_allowed_organization_ids="")
    assert parse_allowed_organization_ids(s) is None


def test_parse_allowed_csv() -> None:
    s = Settings(ask_allowed_organization_ids=" 3 , 1 ")
    assert parse_allowed_organization_ids(s) == frozenset({1, 3})


def test_parse_allowed_invalid_raises() -> None:
    s = Settings(ask_allowed_organization_ids="1,foo")
    with pytest.raises(ValueError, match="invalid segment"):
        parse_allowed_organization_ids(s)


def test_enforce_blocks_disallowed_org() -> None:
    from fastapi import HTTPException

    s = Settings(ask_allowed_organization_ids="7")
    with pytest.raises(HTTPException) as ei:
        enforce_ask_organization_allowed(s, 99)
    assert ei.value.status_code == 403


def test_enforce_allows_listed_org() -> None:
    s = Settings(ask_allowed_organization_ids="7,12")
    enforce_ask_organization_allowed(s, 7)
