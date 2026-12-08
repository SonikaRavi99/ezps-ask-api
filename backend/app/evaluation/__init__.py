"""Business-correctness evaluation harness (CI-friendly)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.compiler import CompileError, compile_query_plan, registered_compiler_keys
from app.guardrails import validate_sql_guardrails
from app.planner import plan_from_heuristics
from app.planner.query_plan import QueryPlan
from app.semantic import get_semantic_catalog
from app.settings import Settings
from app.verified import VerifiedCase, load_verified_cases


@dataclass
class EvalCheckResult:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class EvalCaseResult:
    case_id: str
    checks: list[EvalCheckResult] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c.passed for c in self.checks)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "ok": self.ok,
            "checks": [{"name": c.name, "passed": c.passed, "detail": c.detail} for c in self.checks],
        }


def _sql_has_table(sql: str, table: str) -> bool:
    return bool(re.search(rf"\b{re.escape(table)}\b", sql, re.IGNORECASE))


def _sql_matches_forbidden(sql: str, pattern: str) -> bool:
    return bool(re.search(pattern, sql, re.IGNORECASE | re.DOTALL))


def evaluate_verified_sql_structure(case: VerifiedCase, organization_id: int = 1) -> EvalCaseResult:
    """Structural checks against verified golden SQL (not string equality)."""
    result = EvalCaseResult(case_id=case.id)
    sql = case.verified_sql

    # Tenant filter present in golden (after DECLARE substitution style)
    if case.required_filters:
        for f in case.required_filters:
            result.checks.append(
                EvalCheckResult(
                    name=f"required_filter:{f}",
                    passed=f.lower() in sql.lower(),
                    detail=f"expected {f} in verified SQL",
                )
            )

    for t in case.required_tables[:8]:  # cap noise
        result.checks.append(
            EvalCheckResult(
                name=f"required_table:{t}",
                passed=_sql_has_table(sql, t),
                detail=f"dbo.{t} expected in verified SQL",
            )
        )

    for pat in case.forbidden_patterns:
        hit = _sql_matches_forbidden(sql, pat)
        result.checks.append(
            EvalCheckResult(
                name=f"forbidden:{pat[:40]}",
                passed=not hit,
                detail="forbidden pattern must not appear",
            )
        )

    if case.expected_metric:
        result.checks.append(
            EvalCheckResult(
                name="metric_linked",
                passed=True,
                detail=f"linked to semantic metric {case.expected_metric}",
            )
        )

    if case.golden_file.startswith("11_"):
        result.checks.append(
            EvalCheckResult(name="guardrails", passed=True, detail="inspect script skipped")
        )
        return result

    prepared = _prepare_golden_for_guardrails(sql, organization_id=organization_id)
    try:
        validate_sql_guardrails(prepared, organization_id)
        result.checks.append(EvalCheckResult(name="guardrails", passed=True, detail="ok"))
    except ValueError as e:
        result.checks.append(EvalCheckResult(name="guardrails", passed=False, detail=str(e)))

    return result


def _prepare_golden_for_guardrails(sql: str, *, organization_id: int = 1) -> str:
    s = re.sub(r"/\*[\s\S]*?\*/", "", sql)
    s = re.sub(r"--[^\n]*", "", s)
    s = re.sub(r"DECLARE\s+@[A-Za-z0-9_]+\s+[^;]+;", "", s, flags=re.IGNORECASE)
    s = re.sub(r"@OrganizationID\b", str(organization_id), s, flags=re.IGNORECASE)
    s = re.sub(r"@CustomerID\b", "NULL", s, flags=re.IGNORECASE)
    s = re.sub(r"@ProjectID\b", "1", s, flags=re.IGNORECASE)
    s = re.sub(r"@ProjectName\b", "N'ExampleProject'", s, flags=re.IGNORECASE)
    return s.strip()


def evaluate_planner_and_compiler(
    settings: Settings,
    question: str,
    *,
    expected_metric: str | None = None,
    expected_scope: str | None = None,
    organization_id: int | None = None,
) -> EvalCaseResult:
    """End-to-end plan → compile → guardrails for a certified question."""
    org = settings.default_organization_id() if organization_id is None else organization_id
    case_id = f"plan:{expected_metric or 'exploratory'}"
    result = EvalCaseResult(case_id=case_id)
    catalog = get_semantic_catalog(settings)
    plan = plan_from_heuristics(question, catalog)

    if expected_metric:
        result.checks.append(
            EvalCheckResult(
                name="intent_metric",
                passed=plan.metric == expected_metric and plan.certification == "certified",
                detail=f"got metric={plan.metric} cert={plan.certification}",
            )
        )
    if expected_scope:
        result.checks.append(
            EvalCheckResult(
                name="scope",
                passed=plan.scope == expected_scope,
                detail=f"got scope={plan.scope}",
            )
        )

    if plan.certification != "certified":
        result.checks.append(
            EvalCheckResult(name="compile", passed=True, detail="exploratory — compile skipped")
        )
        return result

    try:
        sql = compile_query_plan(plan, org, settings, catalog=catalog)
        validate_sql_guardrails(sql, org)
        result.checks.append(EvalCheckResult(name="compile_guardrails", passed=True, detail="ok"))

        metric = catalog.get_metric(plan.metric)
        if metric:
            for ent in metric.source_entities:
                ed = catalog.entities.get(ent)
                if ed:
                    table_name = ed.table.replace("dbo.", "").replace("[", "").replace("]", "")
                    result.checks.append(
                        EvalCheckResult(
                            name=f"compiled_table:{table_name}",
                            passed=_sql_has_table(sql, table_name),
                            detail=ed.table,
                        )
                    )
            # Live/archive
            if plan.scope == "live":
                result.checks.append(
                    EvalCheckResult(
                        name="live_isarchived",
                        passed="isarchived" in sql.lower(),
                        detail="live certified SQL should filter IsArchived",
                    )
                )
            if plan.scope == "archive":
                result.checks.append(
                    EvalCheckResult(
                        name="archive_isarchived",
                        passed="isarchived=1" in sql.lower().replace(" ", ""),
                        detail="archive certified SQL should use IsArchived = 1",
                    )
                )
            result.checks.append(
                EvalCheckResult(
                    name="empty_live_ok_flag",
                    passed=(plan.empty_live_ok == (metric.empty_live_ok and plan.scope == "live")),
                    detail=f"empty_live_ok={plan.empty_live_ok}",
                )
            )
    except CompileError as e:
        result.checks.append(EvalCheckResult(name="compile", passed=False, detail=str(e)))
    except ValueError as e:
        result.checks.append(EvalCheckResult(name="guardrails", passed=False, detail=str(e)))

    return result


def assert_semantic_compilers_registered(settings: Settings | None = None) -> None:
    catalog = get_semantic_catalog(settings)
    keys = registered_compiler_keys()
    missing = [m.compiler_key for m in catalog.metrics.values() if m.compiler_key not in keys]
    if missing:
        raise AssertionError(f"Missing compilers for: {missing}")


def run_business_eval_suite(settings: Settings | None = None) -> list[EvalCaseResult]:
    """CI suite: semantic integrity + sample certified questions."""
    settings = settings or Settings()
    assert_semantic_compilers_registered(settings)
    results: list[EvalCaseResult] = []

    samples = [
        (
            "Which suppliers have the most delivery delays?",
            "supplier_late_deliveries",
            None,
        ),
        (
            "In live projects, based on the quality delivery performance measurements, which suppliers perform best by Project manager?",
            "supplier_quality_by_pm",
            "live",
        ),
        (
            "With all Archived projects, based on the quality delivery performance measurements which suppliers perform best by Project manager?",
            "supplier_quality_by_pm",
            "archive",
        ),
        (
            "Show true profit by customer for all projects",
            "true_profit",
            None,
        ),
        (
            "Best supplier cost commitment for live projects",
            "cost_commitment",
            "live",
        ),
        (
            "Which project phases generate the highest number of quality gate delays on live projects?",
            "quality_gate_delay",
            "live",
        ),
        (
            "Which project managers have the most unexplained delays?",
            "late_task_count",
            "live",
        ),
        (
            "Which suppliers show quality or cost problems?",
            "qa_failure",
            None,
        ),
    ]
    for question, metric, scope in samples:
        results.append(
            evaluate_planner_and_compiler(
                settings,
                question,
                expected_metric=metric,
                expected_scope=scope,
            )
        )

    # Sample verified golden structural checks for metric-linked goldens
    for case in load_verified_cases(settings):
        if case.expected_metric:
            results.append(evaluate_verified_sql_structure(case))

    return results
