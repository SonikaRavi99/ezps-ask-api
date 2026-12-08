"""Business-correctness evaluation for semantic layer + certified compiler."""

from __future__ import annotations

import re

from app.compiler import compile_query_plan, registered_compiler_keys
from app.evaluation import (
    assert_semantic_compilers_registered,
    evaluate_planner_and_compiler,
    run_business_eval_suite,
)
from app.guardrails import validate_sql_guardrails
from app.planner import plan_from_heuristics
from app.pipeline import resolve_sql_for_question
from app.semantic import get_semantic_catalog
from app.settings import Settings
from app.verified import load_verified_cases


def test_semantic_catalog_loads_initial_metrics() -> None:
    cat = get_semantic_catalog(Settings(), reload=True)
    expected = {
        "late_task_count",
        "quality_gate_delay",
        "supplier_late_deliveries",
        "qa_failure",
        "true_profit",
        "cost_commitment",
        "supplier_quality_by_pm",
    }
    assert expected <= set(cat.metrics.keys())
    assert "project" in cat.entities
    assert "project_cost" in cat.entities
    assert cat.ambiguities  # region / phase_status / risk→issue flagged


def test_all_metric_compilers_registered() -> None:
    assert_semantic_compilers_registered(Settings())
    assert "true_profit" in registered_compiler_keys()


def test_planner_certifies_supplier_quality_live() -> None:
    cat = get_semantic_catalog(Settings(), reload=True)
    q = (
        "In live projects, based on the quality delivery performance measurements, "
        "which suppliers perform best by Project manager?"
    )
    plan = plan_from_heuristics(q, cat)
    assert plan.certification == "certified"
    assert plan.metric == "supplier_quality_by_pm"
    assert plan.scope == "live"
    assert plan.empty_live_ok is True


def test_quality_gate_compiler_zero_fills_phases() -> None:
    settings = Settings()
    org = settings.default_organization_id()
    cat = get_semantic_catalog(settings, reload=True)
    plan = plan_from_heuristics(
        "Which project phases generate the least number of quality gate delays on live projects?",
        cat,
    )
    assert plan.metric == "quality_gate_delay"
    assert any("ASC" in x.upper() for x in plan.order_by)
    sql = compile_query_plan(plan, org, settings, catalog=cat)
    validate_sql_guardrails(sql, org)
    compact = re.sub(r"\s+", " ", sql)
    assert "VALUES" in sql
    assert "LEFT JOIN" in compact.upper()
    assert "Initiate" in sql and "Close" in sql
    assert "ORDER BY quality_gate_delay_count ASC" in compact


def test_compiler_emits_tenant_and_live_filter() -> None:
    settings = Settings()
    org = settings.default_organization_id()
    cat = get_semantic_catalog(settings, reload=True)
    plan = plan_from_heuristics(
        "Best supplier cost commitment for live projects",
        cat,
    )
    sql = compile_query_plan(plan, org, settings, catalog=cat)
    validate_sql_guardrails(sql, org)
    compact = sql.replace(" ", "")
    assert f"OrganizationID={org}" in compact
    assert "IsArchived" in sql


def test_empty_live_ok_skips_broadening_flag() -> None:
    settings = Settings()
    cat = get_semantic_catalog(settings, reload=True)
    plan = plan_from_heuristics(
        "In live projects, based on the quality delivery performance measurements, "
        "which suppliers perform best by Project manager?",
        cat,
    )
    assert plan.empty_live_ok is True


def test_verified_repository_wraps_all_goldens() -> None:
    cases = load_verified_cases(Settings())
    names = {c.golden_file for c in cases}
    # Preserve 64 numbered goldens (01–64) plus 02b; 00/11 may be present
    assert "62_customers_true_profit_from_projectcost.sql" in names
    assert "63_suppliers_quality_by_pm_live.sql" in names
    assert "26_unexplained_delays_by_project_manager.sql" in names
    linked = [c for c in cases if c.expected_metric]
    assert len(linked) >= 7


def test_business_eval_suite_passes() -> None:
    results = run_business_eval_suite(Settings())
    failed = [r for r in results if not r.ok]
    assert not failed, [r.to_dict() for r in failed[:5]]


def test_pipeline_certified_without_llm(monkeypatch) -> None:
    settings = Settings(semantic_layer_enabled=True, semantic_planner_mode="heuristic")

    def _boom(*_a, **_k):
        raise AssertionError("exploratory generate_sql should not run for certified")

    monkeypatch.setattr("app.pipeline.generate_sql", _boom)
    out = resolve_sql_for_question(
        settings,
        "Show true profit by customer",
        settings.default_organization_id(),
    )
    assert out.certification == "certified"
    assert out.metric == "true_profit"
    assert out.path == "semantic_compiler"
    assert "ProjectCost" in out.sql
    assert "RevenueExVAT" in out.sql


def test_evaluate_planner_sample() -> None:
    r = evaluate_planner_and_compiler(
        Settings(),
        "Which suppliers have the most delivery delays?",
        expected_metric="supplier_late_deliveries",
    )
    assert r.ok, r.to_dict()
