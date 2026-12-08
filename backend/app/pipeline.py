"""Ask pipeline: certified (semantic) vs exploratory (existing NL→SQL)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.compiler import CompileError, compile_query_plan
from app.nl2sql import generate_sql
from app.planner.query_plan import QueryPlan
from app.planner import build_query_plan
from app.semantic import SemanticCatalog, get_semantic_catalog
from app.settings import Settings


@dataclass
class AskPipelineResult:
    sql: str
    plan: QueryPlan
    certification: str
    metric: str | None = None
    path: str = "exploratory"
    empty_live_ok: bool = False
    attempts_llm: int = 0
    warnings: list[str] = field(default_factory=list)
    plan_notes: str | None = None

    def response_fields(self) -> dict[str, Any]:
        return {
            "certification": self.certification,
            "interpreted_metric": self.metric,
            "interpreted_intent": self.plan.intent,
            "query_plan": self.plan.model_dump(),
            "execution_path": self.path,
            "empty_live_ok": self.empty_live_ok,
        }


def resolve_sql_for_question(
    settings: Settings,
    question: str,
    organization_id: int,
    *,
    catalog: SemanticCatalog | None = None,
    prior_sql: str | None = None,
    failure_reason: str | None = None,
    force_exploratory: bool = False,
    allow_certified_retry: bool = False,
) -> AskPipelineResult:
    """
    Prefer certified semantic compile; fall back to existing generate_sql exploratory path.

    Certified queries must NOT be silently rewritten by exploratory repair.
    Callers should set force_exploratory only for questions that were never certified,
    or allow_certified_retry=True to re-run the same certified compile (not NL→SQL).
    """
    catalog = catalog or get_semantic_catalog(settings)

    if not settings.semantic_layer_enabled:
        sql = generate_sql(
            settings,
            question,
            organization_id,
            prior_sql=prior_sql,
            failure_reason=failure_reason,
        )
        plan = QueryPlan(certification="exploratory", notes="Semantic layer disabled.")
        return AskPipelineResult(
            sql=sql,
            plan=plan,
            certification="exploratory",
            path="exploratory_nl2sql",
            attempts_llm=1,
        )

    # First pass (or explicit certified retry): plan → resolve → compile
    if not force_exploratory:
        plan = build_query_plan(settings, question, catalog=catalog)
        if plan.certification == "certified" and plan.metric:
            try:
                sql = compile_query_plan(plan, organization_id, settings, catalog=catalog)
                return AskPipelineResult(
                    sql=sql,
                    plan=plan,
                    certification="certified",
                    metric=plan.metric,
                    path="semantic_compiler",
                    empty_live_ok=plan.empty_live_ok,
                    attempts_llm=0 if settings.semantic_planner_mode == "heuristic" else 1,
                    plan_notes=plan.notes,
                )
            except CompileError as e:
                plan = plan.model_copy(
                    update={
                        "certification": "exploratory",
                        "notes": f"Certified compile failed ({e}); exploratory fallback.",
                    }
                )
                # Fall through to exploratory only when compile itself failed
                sql = generate_sql(settings, question, organization_id)
                return AskPipelineResult(
                    sql=sql,
                    plan=plan,
                    certification="exploratory",
                    metric=None,
                    path="exploratory_nl2sql",
                    attempts_llm=1,
                    plan_notes=plan.notes,
                    warnings=[
                        "Answer is exploratory — certified compile failed; "
                        "not a certified semantic answer."
                    ],
                )

        if allow_certified_retry:
            # Caller asked to retry but plan is not certified — fall through exploratory
            pass
        elif prior_sql is None and not force_exploratory:
            # Uncertified first attempt → exploratory
            sql = generate_sql(settings, question, organization_id)
            return AskPipelineResult(
                sql=sql,
                plan=plan,
                certification="exploratory",
                metric=plan.metric,
                path="exploratory_nl2sql",
                attempts_llm=1,
                plan_notes=plan.notes,
                warnings=["Answer is exploratory — not backed by a certified semantic metric."],
            )

    # Exploratory repair path (never labels as certified)
    sql = generate_sql(
        settings,
        question,
        organization_id,
        prior_sql=prior_sql,
        failure_reason=failure_reason,
    )
    plan = QueryPlan(
        intent="UNKNOWN",
        certification="exploratory",
        notes="Exploratory path (repair or forced).",
    )
    return AskPipelineResult(
        sql=sql,
        plan=plan,
        certification="exploratory",
        path="exploratory_nl2sql",
        attempts_llm=1,
        plan_notes=plan.notes,
        warnings=["Answer is exploratory — not backed by a certified semantic metric."],
    )
