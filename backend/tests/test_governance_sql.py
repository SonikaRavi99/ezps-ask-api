"""Governance SQL helpers (no database)."""

from __future__ import annotations

from app.governance_sql import (
    parse_int_csv,
    project_portfolio_where_clause,
    risk_score_alias,
    risk_scale_where_clause,
    task_has_started_predicate,
    task_overdue_predicate,
    task_planned_end_date_expr,
    task_planned_start_date_expr,
    task_planned_window_active_predicate,
    task_threat_to_project_predicate,
    project_portfolio_location_expr,
    open_raid_issue_predicate,
)
from app.settings import Settings


def test_parse_int_csv() -> None:
    assert parse_int_csv("1,3,5") == (1, 3, 5)
    assert parse_int_csv("") == ()


def test_risk_score_alias_is_product() -> None:
    expr = risk_score_alias("r")
    assert "r.Likelihood" in expr and "r.Impact" in expr
    assert "*" in expr


def test_risk_scale_filter_from_settings() -> None:
    s = Settings(risk_likelihood_scale_values="1,3,5", risk_impact_scale_values="1,3,5")
    clause = risk_scale_where_clause(s, "r")
    assert "Likelihood IN (1,3,5)" in clause
    assert "Impact IN (1,3,5)" in clause


def test_inflight_not_hardcoded_ids() -> None:
    s = Settings(default_project_portfolio_scope="inflight", governance_live_project_ids="")
    clause = project_portfolio_where_clause(s, "p")
    assert "IsArchived" in clause
    assert "601" not in clause


def test_task_overdue_requires_started_and_start_date() -> None:
    s = Settings(task_status_not_started="2")
    pred = task_overdue_predicate("t", settings=s)
    assert "IsTaskStarted = 1" in pred
    assert "EndDate" in pred
    assert "StartDate" in pred or task_planned_start_date_expr("t") in pred
    assert "104" in pred


def test_task_has_started_excludes_not_started_status() -> None:
    s = Settings(task_status_not_started="2")
    pred = task_has_started_predicate("t", s)
    assert "IsTaskStarted = 1" in pred
    assert "2" in pred


def test_task_planned_window_uses_start_date() -> None:
    pred = task_planned_window_active_predicate("t")
    assert "StartDate" in pred or task_planned_start_date_expr("t") in pred


def test_task_threat_uses_project_threshold() -> None:
    s = Settings(task_status_threat_red="5")
    pred = task_threat_to_project_predicate("t", "p", s)
    assert "ProjectThreshold" in pred
    assert "IsTaskStarted = 1" in pred


def test_portfolio_location_expr() -> None:
    expr = project_portfolio_location_expr("p")
    assert "IsArchived" in expr
    assert "Archive" in expr and "Inflight" in expr


def test_open_raid_issue_predicate() -> None:
    s = Settings(risk_open_status_value=1)
    pred = open_raid_issue_predicate("i", s)
    assert "Status = 1" in pred
