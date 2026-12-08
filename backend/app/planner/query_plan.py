"""QueryPlan model — kept separate to avoid circular imports."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

IntentKind = Literal["SIMPLE", "JOIN", "GOVERNANCE", "ANALYTICAL", "UNKNOWN"]
ScopeKind = Literal["live", "archive", "all"]
CertificationKind = Literal["certified", "exploratory"]


class QueryPlan(BaseModel):
    """Structured intent produced by the planner (not SQL)."""

    intent: IntentKind = "UNKNOWN"
    metric: str | None = None
    entity: str | None = None
    dimensions: list[str] = Field(default_factory=list)
    filters: list[dict[str, Any]] = Field(default_factory=list)
    time_range: dict[str, Any] | None = None
    scope: ScopeKind | None = None
    aggregation: str | None = None
    order_by: list[str] = Field(default_factory=list)
    limit: int | None = None
    governance_operation: str | None = None
    # Always exploratory until Semantic Resolver promotes the plan.
    certification: CertificationKind = "exploratory"
    confidence: float = 0.0
    notes: str | None = None
    empty_live_ok: bool = False
