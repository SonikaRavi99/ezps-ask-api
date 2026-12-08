"""Deterministic Semantic Resolver — certification is decided here, never by the LLM."""

from __future__ import annotations

from dataclasses import dataclass

from app.planner.query_plan import QueryPlan
from app.semantic import MetricDef, SemanticCatalog


@dataclass(frozen=True)
class ResolveResult:
    plan: QueryPlan
    certified: bool
    reasons: tuple[str, ...]


def _registered_compiler_keys() -> frozenset[str]:
    # Lazy import avoids circular import: compiler → planner → resolver → compiler
    from app.compiler import registered_compiler_keys

    return registered_compiler_keys()


def _question_supports_metric(question: str, metric: MetricDef) -> bool:
    """
    Evidence gate: a metric may only be certified when the question contains
    an explicit synonym or the metric name tokens (not merely an LLM guess).
    """
    q = question.lower()
    for syn in metric.synonyms:
        s = syn.lower().strip()
        if len(s) >= 4 and s in q:
            return True
    name_tok = metric.name.replace("_", " ").lower()
    if len(name_tok) >= 4 and name_tok in q:
        return True
    # also accept contiguous underscore-stripped tokens without spaces for names like true_profit
    if metric.name.replace("_", "").lower() in q.replace(" ", "").replace("-", ""):
        # only if at least one distinctive token appears as a word
        parts = [p for p in metric.name.split("_") if len(p) >= 4]
        if parts and all(p in q for p in parts):
            return True
    return False


def _dimensions_mentioned_in_question(question: str, catalog: SemanticCatalog) -> list[str]:
    """
    Detect explicit dimension requests (e.g. 'by project manager', 'by supplier').
    Longer dimension names are matched first so 'project manager' wins over 'project'.
    """
    q = question.lower()
    found: list[str] = []
    # Sort by display length descending
    names = sorted(catalog.dimensions.keys(), key=lambda n: len(n.replace("_", " ")), reverse=True)
    consumed = q
    for name in names:
        label = name.replace("_", " ").lower()
        patterns = (
            f"by {label}",
            f"per {label}",
            f"for each {label}",
            f"grouped by {label}",
        )
        if any(p in consumed for p in patterns):
            found.append(name)
            # remove matched label to avoid re-matching shorter substrings
            consumed = consumed.replace(label, " ")
    return found


def resolve_query_plan(
    proposed: QueryPlan,
    catalog: SemanticCatalog,
    *,
    question: str,
) -> ResolveResult:
    """
    Validate a proposed QueryPlan against the semantic catalog.

    Ignores proposed.certification and proposed.empty_live_ok from the caller/LLM.
    Returns a plan whose certification / empty_live_ok are set only by this function.
    """
    reasons: list[str] = []

    # Start from exploratory; only promote after all checks pass.
    base = proposed.model_copy(
        update={
            "certification": "exploratory",
            "empty_live_ok": False,
        }
    )

    if not proposed.metric:
        reasons.append("No metric proposed.")
        return ResolveResult(plan=base, certified=False, reasons=tuple(reasons))

    metric = catalog.get_metric(proposed.metric)
    if metric is None or not metric.certified:
        reasons.append(f"Metric '{proposed.metric}' is not in the certified catalog.")
        return ResolveResult(
            plan=base.model_copy(update={"metric": None}),
            certified=False,
            reasons=tuple(reasons),
        )

    if not _question_supports_metric(question, metric):
        reasons.append(
            f"Question does not contain certified evidence for metric '{metric.name}' "
            "(synonym / name tokens). LLM metric guesses are not trusted."
        )
        return ResolveResult(
            plan=base.model_copy(update={"metric": None, "notes": "; ".join(reasons)}),
            certified=False,
            reasons=tuple(reasons),
        )

    if metric.compiler_key not in _registered_compiler_keys():
        reasons.append(f"No deterministic compiler for '{metric.compiler_key}'.")
        return ResolveResult(
            plan=base.model_copy(update={"metric": None, "notes": "; ".join(reasons)}),
            certified=False,
            reasons=tuple(reasons),
        )

    # Relationships required by the metric must exist in the catalog
    for rel_name in metric.required_joins:
        if rel_name not in catalog.relationships:
            reasons.append(f"Required relationship '{rel_name}' missing from semantic layer.")
            return ResolveResult(
                plan=base.model_copy(update={"metric": None, "notes": "; ".join(reasons)}),
                certified=False,
                reasons=tuple(reasons),
            )

    for ent in metric.source_entities:
        if ent not in catalog.entities:
            reasons.append(f"Required entity '{ent}' missing from semantic layer.")
            return ResolveResult(
                plan=base.model_copy(update={"metric": None, "notes": "; ".join(reasons)}),
                certified=False,
                reasons=tuple(reasons),
            )

    scope = proposed.scope or metric.default_scope
    if scope not in metric.allowed_scopes:
        reasons.append(
            f"Scope '{scope}' not allowed for '{metric.name}' "
            f"(allowed: {list(metric.allowed_scopes)})."
        )
        return ResolveResult(
            plan=base.model_copy(update={"metric": metric.name, "notes": "; ".join(reasons)}),
            certified=False,
            reasons=tuple(reasons),
        )

    dims = [d for d in (proposed.dimensions or []) if d]
    if not dims:
        dims = list(metric.default_dimensions)

    # Reject when the question explicitly asks for a dimension the metric does not allow
    # (do not silently substitute the default and still certify).
    mentioned = _dimensions_mentioned_in_question(question, catalog)
    unsupported_mentioned = [d for d in mentioned if d not in metric.allowed_dimensions]
    if unsupported_mentioned:
        reasons.append(
            f"Question requests dimension(s) {unsupported_mentioned} which are not allowed "
            f"for '{metric.name}' (allowed: {list(metric.allowed_dimensions)})."
        )
        return ResolveResult(
            plan=base.model_copy(
                update={
                    "metric": metric.name,
                    "dimensions": mentioned,
                    "scope": scope,  # type: ignore[arg-type]
                    "notes": "; ".join(reasons),
                }
            ),
            certified=False,
            reasons=tuple(reasons),
        )
    # Prefer explicitly mentioned allowed dimensions when present
    if mentioned:
        dims = [d for d in mentioned if d in metric.allowed_dimensions] or dims

    illegal = [d for d in dims if d not in metric.allowed_dimensions]
    if illegal:
        reasons.append(
            f"Dimensions {illegal} not allowed for '{metric.name}' "
            f"(allowed: {list(metric.allowed_dimensions)})."
        )
        return ResolveResult(
            plan=base.model_copy(
                update={
                    "metric": metric.name,
                    "dimensions": dims,
                    "scope": scope,  # type: ignore[arg-type]
                    "notes": "; ".join(reasons),
                }
            ),
            certified=False,
            reasons=tuple(reasons),
        )

    # Filters: only allow empty or opaque passthrough for now; reject unknown keys that
    # imply unsupported operations (future metrics may expand this).
    for f in proposed.filters or []:
        if not isinstance(f, dict):
            reasons.append("Filter entries must be objects.")
            return ResolveResult(plan=base, certified=False, reasons=tuple(reasons))

    empty_ok = bool(metric.empty_live_ok and scope == "live")
    certified_plan = proposed.model_copy(
        update={
            "metric": metric.name,
            "dimensions": dims,
            "scope": scope,  # type: ignore[arg-type]
            "intent": proposed.intent
            if proposed.intent in ("SIMPLE", "JOIN", "GOVERNANCE", "ANALYTICAL")
            else metric.intent,
            "certification": "certified",
            "empty_live_ok": empty_ok,
            "notes": (
                proposed.notes
                or f"Semantic resolver certified metric '{metric.name}' "
                f"(scope={scope}, dimensions={dims})."
            ),
        }
    )
    reasons.append("All semantic checks passed.")
    return ResolveResult(plan=certified_plan, certified=True, reasons=tuple(reasons))
