"""Validation-phase tests: deterministic certification, false-certify, empty, security."""

from __future__ import annotations

import os

import pytest

from app.compiler import compile_query_plan
from app.guardrails import validate_sql_guardrails
from app.planner import QueryPlan, build_query_plan, propose_plan_from_heuristics
from app.pipeline import resolve_sql_for_question
from app.semantic import get_semantic_catalog
from app.semantic.resolver import resolve_query_plan
from app.settings import Settings

ORG = Settings().default_organization_id()


CERTIFIED_QUESTIONS = [
    ("late_task_count", "Which project managers have the most unexplained delays?"),
    ("late_task_count", "Show late tasks by project manager on live projects"),
    ("quality_gate_delay", "Which project phases generate the highest number of quality gate delays on live projects?"),
    ("quality_gate_delay", "Show QG delays by phase for archived projects"),
    ("supplier_late_deliveries", "Which suppliers have the most delivery delays?"),
    ("supplier_late_deliveries", "What are the late supplier deliveries?"),
    ("supplier_late_deliveries", "Show late supplier deliveries by supplier"),
    ("supplier_late_deliveries", "Show supplier late deliveries by supplier"),
    ("qa_failure", "Which suppliers show quality or cost problems?"),
    ("qa_failure", "Show increasing defect rates for suppliers"),
    ("true_profit", "What is true profit?"),
    ("true_profit", "Show true profit by customer"),
    ("true_profit", "Show true profit by project manager"),
    ("true_profit", "Show true profit by project"),
    ("true_profit", "Show actual profit margin by project"),
    ("cost_commitment", "Best supplier cost commitment for live projects"),
    ("cost_commitment", "Supplier cost commitment on archived projects"),
    (
        "supplier_quality_by_pm",
        "In live projects, based on the quality delivery performance measurements, "
        "which suppliers perform best by Project manager?",
    ),
    (
        "supplier_quality_by_pm",
        "With all Archived projects, based on the quality delivery performance measurements "
        "which suppliers perform best by Project manager?",
    ),
]


FALSE_CERTIFY_QUESTIONS = [
    "Which customers consistently deliver profitable projects?",
    "Which customers are the most profitable?",
    "Which projects are financially healthy?",
    "Which suppliers are likely to become late next month?",
    "Why is Project X losing money?",
    "Which suppliers are performing badly?",
    "Show me everything about suppliers",
]


@pytest.fixture(scope="module")
def settings() -> Settings:
    return Settings(semantic_layer_enabled=True, semantic_planner_mode="heuristic")


@pytest.fixture(scope="module")
def catalog(settings: Settings):
    return get_semantic_catalog(settings, reload=True)


@pytest.mark.parametrize("metric,question", CERTIFIED_QUESTIONS)
def test_certified_pack_certifies(settings: Settings, catalog, metric: str, question: str) -> None:
    plan = build_query_plan(settings, question, catalog=catalog)
    assert plan.certification == "certified", plan.notes
    assert plan.metric == metric
    sql = compile_query_plan(plan, ORG, settings, catalog=catalog)
    validate_sql_guardrails(sql, ORG)
    assert "OrganizationID" in sql or "OrganisationID" in sql


def test_llm_cannot_falsely_certify_by_setting_flag(catalog) -> None:
    """Even if a caller/LLM stamps certification=certified, resolver must reject without evidence."""
    forged = QueryPlan(
        intent="ANALYTICAL",
        metric="true_profit",
        dimensions=["customer"],
        scope="all",
        certification="certified",  # forged
        empty_live_ok=True,
        notes="LLM said certified",
    )
    result = resolve_query_plan(
        forged,
        catalog,
        question="Which customers are the most profitable?",
    )
    assert result.certified is False
    assert result.plan.certification == "exploratory"
    assert result.plan.metric is None


def test_llm_metric_guess_without_synonym_is_exploratory(catalog) -> None:
    forged = QueryPlan(
        metric="supplier_late_deliveries",
        dimensions=["supplier"],
        scope="all",
        certification="certified",
    )
    result = resolve_query_plan(
        forged,
        catalog,
        question="Which suppliers are performing badly?",
    )
    assert result.certified is False
    assert result.plan.certification == "exploratory"


@pytest.mark.parametrize("question", FALSE_CERTIFY_QUESTIONS)
def test_ambiguous_questions_not_certified(settings: Settings, catalog, question: str) -> None:
    plan = build_query_plan(settings, question, catalog=catalog)
    assert plan.certification == "exploratory", (question, plan.metric, plan.notes)


def test_actual_profit_margin_by_project_certifies(settings: Settings, catalog) -> None:
    """User-screen wording (David): Actual Profit Margin by project."""
    plan = build_query_plan(settings, "Show actual profit margin by project", catalog=catalog)
    assert plan.certification == "certified"
    assert plan.metric == "true_profit"
    assert "project" in plan.dimensions
    sql = compile_query_plan(plan, ORG, settings, catalog=catalog)
    validate_sql_guardrails(sql, ORG)
    assert "ProjectName" in sql
    assert "actual_profit_margin_amount" in sql


def test_consistently_profitable_stays_exploratory(settings: Settings, catalog) -> None:
    plan = build_query_plan(
        settings,
        "Which customers consistently deliver profitable projects?",
        catalog=catalog,
    )
    assert plan.certification == "exploratory"


def test_late_supplier_deliveries_paraphrase_certifies(settings: Settings, catalog) -> None:
    plan = build_query_plan(settings, "What are the late supplier deliveries?", catalog=catalog)
    assert plan.certification == "certified"
    assert plan.metric == "supplier_late_deliveries"


def test_illegal_scope_not_certified(catalog) -> None:
    # quality_gate_delay does not allow scope=all
    proposed = QueryPlan(
        metric="quality_gate_delay",
        dimensions=["phase_name"],
        scope="all",
    )
    result = resolve_query_plan(
        proposed,
        catalog,
        question="Show quality gate delays for all portfolios",
    )
    assert result.certified is False


def test_empty_live_ok_set_only_for_live(settings: Settings, catalog) -> None:
    live = build_query_plan(
        settings,
        "Best supplier cost commitment for live projects",
        catalog=catalog,
    )
    assert live.certification == "certified"
    assert live.empty_live_ok is True

    archive = build_query_plan(
        settings,
        "Best supplier cost commitment for archived projects",
        catalog=catalog,
    )
    assert archive.certification == "certified"
    assert archive.empty_live_ok is False


def test_certified_empty_does_not_force_exploratory(settings: Settings, monkeypatch) -> None:
    """Pipeline must keep certified path; empty_live_ok queries stay certified."""
    out = resolve_sql_for_question(
        settings,
        "In live projects, based on the quality delivery performance measurements, "
        "which suppliers perform best by Project manager?",
        ORG,
    )
    assert out.certification == "certified"
    assert out.empty_live_ok is True
    assert out.path == "semantic_compiler"


def test_tenant_predicate_checked_not_injected(settings: Settings, catalog) -> None:
    """Document current security model: guardrails CHECK for org predicate; no AST rewrite."""
    plan = build_query_plan(
        settings,
        "Which suppliers have the most delivery delays?",
        catalog=catalog,
    )
    sql = compile_query_plan(plan, ORG, settings, catalog=catalog)
    validate_sql_guardrails(sql, ORG)
    # Wrong tenant literal must fail the check
    bad = sql.replace(f"OrganizationID = {ORG}", "OrganizationID = 99999")
    with pytest.raises(ValueError, match="tenant filter"):
        validate_sql_guardrails(bad, ORG)


def test_compiler_rejects_uncertified_plan(settings: Settings, catalog) -> None:
    from app.compiler import CompileError

    plan = QueryPlan(metric="true_profit", certification="exploratory", dimensions=["customer"])
    with pytest.raises(CompileError):
        compile_query_plan(plan, ORG, settings, catalog=catalog)


def test_propose_then_resolve_ignores_heuristic_self_cert(catalog) -> None:
    """propose_* must not self-certify; only resolver may."""
    proposed = propose_plan_from_heuristics(
        "Show true profit by customer",
        catalog,
    )
    assert proposed.certification == "exploratory"
    resolved = resolve_query_plan(proposed, catalog, question="Show true profit by customer")
    assert resolved.certified is True
    assert resolved.plan.certification == "certified"


@pytest.mark.integration
def test_execute_certified_metrics_against_sql_server(settings: Settings, catalog) -> None:
    """Run compiled certified SQL on the development DB when reachable."""
    if os.environ.get("EZPS_RUN_GOLDEN_DB") != "1":
        # Also attempt a quick connect; skip if timeout
        from app.db import run_query

        try:
            run_query(settings, "SELECT 1 AS ok", max_rows=1)
        except Exception as e:  # noqa: BLE001
            pytest.skip(f"SQL Server not reachable: {e}")

    from app.db import run_query

    results = []
    for metric, question in CERTIFIED_QUESTIONS:
        plan = build_query_plan(settings, question, catalog=catalog)
        if plan.certification != "certified":
            results.append((metric, question, "NOT_CERTIFIED", None))
            continue
        sql = compile_query_plan(plan, ORG, settings, catalog=catalog)
        validate_sql_guardrails(sql, ORG)
        cols, rows = run_query(settings, sql, max_rows=settings.max_result_rows)
        results.append((metric, question, "OK", (len(cols), len(rows))))

    failures = [r for r in results if r[2] != "OK"]
    assert not failures, failures
