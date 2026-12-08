"""Structured query plan — LLM/heuristic interpretation of the user question."""

from __future__ import annotations

import json
import re
from typing import Any, Literal

from langchain_core.messages import HumanMessage, SystemMessage

from app.nl2sql import get_chat_model
from app.planner.query_plan import (
    CertificationKind,
    IntentKind,
    QueryPlan,
    ScopeKind,
)
from app.semantic import MetricDef, SemanticCatalog, get_semantic_catalog
from app.semantic.resolver import resolve_query_plan
from app.settings import Settings

# Re-export for `from app.planner import QueryPlan`
__all__ = [
    "QueryPlan",
    "IntentKind",
    "ScopeKind",
    "CertificationKind",
    "propose_plan_from_heuristics",
    "plan_from_heuristics",
    "propose_plan_with_llm",
    "plan_with_llm",
    "build_query_plan",
]


def _infer_scope(question: str, metric: MetricDef | None) -> ScopeKind:
    q = question.lower()
    if re.search(r"\barchiv", q) or re.search(r"\bclosed\b", q):
        return "archive"
    if re.search(r"\b(live|inflight|active|wip)\b", q):
        return "live"
    if metric:
        return metric.default_scope if metric.default_scope in ("live", "archive", "all") else "live"  # type: ignore[return-value]
    return "live"


def _infer_intent(question: str, metric: MetricDef | None) -> IntentKind:
    q = question.lower()
    if metric:
        return metric.intent if metric.intent in ("SIMPLE", "JOIN", "GOVERNANCE", "ANALYTICAL") else "ANALYTICAL"  # type: ignore[return-value]
    if re.search(r"\b(why|root cause|governance|unexplained|raid)\b", q):
        return "GOVERNANCE"
    if re.search(r"\b(join|across|between)\b", q):
        return "JOIN"
    if re.search(r"\b(how many|count|list|show)\b", q):
        return "SIMPLE"
    return "UNKNOWN"


def propose_plan_from_heuristics(
    question: str,
    catalog: SemanticCatalog,
) -> QueryPlan:
    """
    Propose a QueryPlan from synonyms (no certification decision).
    Certification is applied only by resolve_query_plan().
    """
    metric = catalog.match_metric_by_synonym(question)
    if metric is None:
        return QueryPlan(
            intent=_infer_intent(question, None),
            certification="exploratory",
            confidence=0.2,
            notes="No metric synonym matched.",
            scope=_infer_scope(question, None),
        )

    dims = list(metric.default_dimensions)
    q = question.lower()
    if "project manager" in q or "projectmanager" in q or re.search(r"\bpm\b", q):
        if "project_manager" in metric.allowed_dimensions and "project_manager" not in dims:
            dims.insert(0, "project_manager")
    elif re.search(r"\bby projects?\b|\bper project\b|\beach project\b", q):
        if "project" in metric.allowed_dimensions:
            dims = ["project"] + [d for d in dims if d != "project"]
    if "supplier" in q and "supplier" in metric.allowed_dimensions and "supplier" not in dims:
        dims.append("supplier")
    if "customer" in q and "customer" in metric.allowed_dimensions and "customer" not in dims:
        dims = ["customer"] + [d for d in dims if d != "customer"]

    scope = _infer_scope(question, metric)
    order_by: list[str] = []
    if metric.name == "quality_gate_delay" and re.search(r"\bleast\b|\bfewest\b", q):
        order_by = ["quality_gate_delay_count ASC"]
    return QueryPlan(
        intent=_infer_intent(question, metric),
        metric=metric.name,
        dimensions=[d for d in dims if d in metric.allowed_dimensions] or list(metric.default_dimensions),
        scope=scope if scope in metric.allowed_scopes else metric.default_scope,  # type: ignore[arg-type]
        certification="exploratory",  # resolver decides
        confidence=0.85,
        empty_live_ok=False,
        notes=f"Heuristic proposed metric '{metric.name}'.",
        aggregation="group_by_dimensions",
        order_by=order_by,
    )


# Back-compat alias used by older tests/eval harness
def plan_from_heuristics(question: str, catalog: SemanticCatalog) -> QueryPlan:
    proposed = propose_plan_from_heuristics(question, catalog)
    return resolve_query_plan(proposed, catalog, question=question).plan


def _extract_json_object(text: str) -> dict[str, Any] | None:
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    raw = fence.group(1).strip() if fence else text.strip()
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", raw)
        if not m:
            return None
        try:
            data = json.loads(m.group(0))
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            return None


def propose_plan_with_llm(
    settings: Settings,
    question: str,
    catalog: SemanticCatalog,
) -> QueryPlan:
    """LLM proposes plan fields only. certification in JSON is IGNORED."""
    summaries = catalog.list_metric_summaries()
    system = f"""You are the EZPS query planner. Output ONE JSON object only (no SQL).

Interpret the user question into a structured plan.
Do NOT invent metric formulas, join paths, or live/archive rules.
Choose metric names ONLY from the catalog below, or set metric to null.

You may suggest intent/metric/dimensions/scope/filters.
Do NOT decide certification — the application decides that.

Catalog:
{json.dumps(summaries, indent=2)}

Intent: SIMPLE | JOIN | GOVERNANCE | ANALYTICAL | UNKNOWN
Scope: live | archive | all

JSON:
{{
  "intent": "...",
  "metric": "name or null",
  "dimensions": ["..."],
  "scope": "live|archive|all",
  "filters": [],
  "confidence": 0.0,
  "notes": "short"
}}
"""
    llm = get_chat_model(settings, temperature=0.0)
    messages = [
        SystemMessage(content=system),
        HumanMessage(content=f"User question:\n{question}"),
    ]
    try:
        resp = llm.invoke(messages)
        content = resp.content if isinstance(resp.content, str) else str(resp.content)
        data = _extract_json_object(content)
    except Exception:  # noqa: BLE001
        return propose_plan_from_heuristics(question, catalog)

    if not data:
        return propose_plan_from_heuristics(question, catalog)

    # Explicitly ignore any certification field the model may still emit
    data.pop("certification", None)
    data.pop("empty_live_ok", None)

    metric_name = data.get("metric")
    metric = catalog.get_metric(metric_name) if metric_name else None
    if metric is None:
        heur = propose_plan_from_heuristics(question, catalog)
        if heur.metric:
            return heur
        return QueryPlan(
            intent=data.get("intent") or "UNKNOWN",
            metric=None,
            dimensions=list(data.get("dimensions") or []),
            scope=data.get("scope") or _infer_scope(question, None),
            filters=list(data.get("filters") or []),
            certification="exploratory",
            confidence=float(data.get("confidence") or 0.3),
            notes=str(data.get("notes") or "LLM plan without known metric."),
        )

    scope = data.get("scope") or metric.default_scope
    dims = [d for d in (data.get("dimensions") or metric.default_dimensions)]
    return QueryPlan(
        intent=data.get("intent") or metric.intent,
        metric=metric.name,
        dimensions=dims,
        scope=scope,
        filters=list(data.get("filters") or []),
        certification="exploratory",  # resolver decides
        confidence=float(data.get("confidence") or 0.8),
        empty_live_ok=False,
        notes=str(data.get("notes") or f"LLM proposed metric {metric.name}"),
        aggregation="group_by_dimensions",
    )


def plan_with_llm(
    settings: Settings,
    question: str,
    catalog: SemanticCatalog,
) -> QueryPlan:
    proposed = propose_plan_with_llm(settings, question, catalog)
    return resolve_query_plan(proposed, catalog, question=question).plan


def build_query_plan(
    settings: Settings,
    question: str,
    *,
    catalog: SemanticCatalog | None = None,
) -> QueryPlan:
    """
    Propose then resolve. Certification is always from Semantic Resolver.
    """
    catalog = catalog or get_semantic_catalog(settings)
    mode = (settings.semantic_planner_mode or "heuristic").strip().lower()

    if mode == "llm":
        proposed = propose_plan_with_llm(settings, question, catalog)
    elif mode == "auto":
        proposed = propose_plan_from_heuristics(question, catalog)
        if not proposed.metric:
            proposed = propose_plan_with_llm(settings, question, catalog)
    else:
        proposed = propose_plan_from_heuristics(question, catalog)

    return resolve_query_plan(proposed, catalog, question=question).plan
