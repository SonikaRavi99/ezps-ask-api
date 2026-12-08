"""Verified-query repository wrapping existing golden SQL files."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.semantic import SemanticCatalog, get_semantic_catalog
from app.settings import Settings

# backend/app/verified -> repo root parents[3]? 
# Path: backend/app/verified/__init__.py -> parents[0]=verified, [1]=app, [2]=backend, [3]=repo
REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_GOLDEN_DIR = REPO_ROOT / "golden_queries"


@dataclass
class VerifiedCase:
    """One verified/eval case derived from a golden query (migration-friendly)."""

    id: str
    golden_file: str
    question: str | None
    verified_sql: str
    expected_intent: str | None = None
    expected_metric: str | None = None
    expected_dimensions: list[str] = field(default_factory=list)
    required_tables: list[str] = field(default_factory=list)
    required_joins: list[str] = field(default_factory=list)
    required_filters: list[str] = field(default_factory=list)
    forbidden_patterns: list[str] = field(default_factory=list)
    expected_columns: list[str] = field(default_factory=list)
    allowed_empty: bool = False
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "golden_file": self.golden_file,
            "question": self.question,
            "expected_intent": self.expected_intent,
            "expected_metric": self.expected_metric,
            "expected_dimensions": self.expected_dimensions,
            "required_tables": self.required_tables,
            "required_filters": self.required_filters,
            "forbidden_patterns": self.forbidden_patterns,
            "allowed_empty": self.allowed_empty,
            "notes": self.notes,
        }


def _read_intent(sql: str) -> str | None:
    m = re.search(r"Intent\s*(?:\([^)]*\))?\s*:\s*([^\n*]+)", sql, re.IGNORECASE)
    return m.group(1).strip() if m else None


def _infer_tables(sql: str) -> list[str]:
    found = re.findall(r"\bdbo\.\[?([A-Za-z0-9_]+)\]?", sql, re.IGNORECASE)
    # preserve order, unique
    out: list[str] = []
    for t in found:
        if t not in out:
            out.append(t)
    return out


def _metric_for_golden(catalog: SemanticCatalog, filename: str) -> str | None:
    for m in catalog.metrics.values():
        if filename in m.verified_goldens:
            return m.name
    return None


def _enrich_from_metric(case: VerifiedCase, catalog: SemanticCatalog) -> VerifiedCase:
    if not case.expected_metric:
        return case
    m = catalog.get_metric(case.expected_metric)
    if not m:
        return case
    case.expected_intent = case.expected_intent or m.intent
    case.expected_dimensions = case.expected_dimensions or list(m.default_dimensions)
    case.allowed_empty = case.allowed_empty or m.empty_live_ok
    # Common forbidden patterns for supplier metrics
    if "supplier" in m.name or "project_cost" in m.source_entities:
        if "ActualCompletiondDate" not in case.forbidden_patterns:
            case.forbidden_patterns.append(r"ActualCompletiondDate\s*>\s*.*ExpectedCompletionDate")
    if m.name in ("cost_commitment", "supplier_quality_by_pm", "quality_gate_delay"):
        case.required_filters = list(
            dict.fromkeys(case.required_filters + ["OrganizationID", "IsDeleted"])
        )
    return case


def load_verified_cases(
    settings: Settings | None = None,
    *,
    catalog: SemanticCatalog | None = None,
) -> list[VerifiedCase]:
    """
    Load all numbered golden SQL files as verified cases.
    Existing 64+ goldens are preserved; metadata is inferred and linked to metrics.
    """
    settings = settings or Settings()
    catalog = catalog or get_semantic_catalog(settings)
    golden_dir = settings.golden_queries_dir or DEFAULT_GOLDEN_DIR
    if not golden_dir.is_dir():
        golden_dir = DEFAULT_GOLDEN_DIR

    cases: list[VerifiedCase] = []
    for path in sorted(golden_dir.glob("[0-9][0-9]*.sql")):
        if path.name.startswith("11_"):
            # exploratory inspect script — keep as verified artifact but mark notes
            pass
        text = path.read_text(encoding="utf-8", errors="replace")
        question = _read_intent(text)
        metric = _metric_for_golden(catalog, path.name)
        case = VerifiedCase(
            id=path.stem,
            golden_file=path.name,
            question=question,
            verified_sql=text,
            expected_metric=metric,
            required_tables=_infer_tables(text),
            required_filters=["OrganizationID"] if "OrganizationID" in text else [],
            notes="Migrated from golden_queries; primary business rules live in semantic layer.",
        )
        case = _enrich_from_metric(case, catalog)
        cases.append(case)
    return cases


def list_verified_golden_filenames(settings: Settings | None = None) -> list[str]:
    return [c.golden_file for c in load_verified_cases(settings)]
