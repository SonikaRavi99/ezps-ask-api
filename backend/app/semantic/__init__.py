"""EZPS Semantic Layer — authoritative business definitions (not prompt text)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from app.settings import Settings


@dataclass(frozen=True)
class EntityDef:
    name: str
    table: str
    alias: str
    primary_key: str | None = None
    tenant_column: str | None = None
    soft_delete_column: str | None = None
    portfolio_column: str | None = None
    shared_catalog: bool = False
    notes: str = ""
    description: str = ""


@dataclass(frozen=True)
class DimensionDef:
    name: str
    entity: str
    description: str = ""
    column: str | None = None
    columns: tuple[str, ...] = ()
    output_alias: str | None = None
    notes: str = ""


@dataclass(frozen=True)
class RelationshipDef:
    name: str
    from_entity: str
    to_entity: str
    join_on: str
    join_type: str = "INNER"
    notes: str = ""


@dataclass(frozen=True)
class MetricDef:
    name: str
    description: str
    compiler_key: str
    formula: str
    source_entities: tuple[str, ...]
    required_joins: tuple[str, ...]
    allowed_dimensions: tuple[str, ...]
    default_dimensions: tuple[str, ...]
    default_scope: str
    allowed_scopes: tuple[str, ...]
    empty_live_ok: bool
    empty_live_ok_reason: str
    synonyms: tuple[str, ...]
    verified_goldens: tuple[str, ...]
    certified: bool = True
    intent: str = "ANALYTICAL"
    notes: str = ""


@dataclass
class SemanticCatalog:
    """Loaded semantic layer for one deployment."""

    version: int
    schema_source: str
    entities: dict[str, EntityDef]
    dimensions: dict[str, DimensionDef]
    relationships: dict[str, RelationshipDef]
    metrics: dict[str, MetricDef]
    rules: dict[str, Any]
    ambiguities: list[dict[str, Any]] = field(default_factory=list)

    def get_metric(self, name: str | None) -> MetricDef | None:
        if not name:
            return None
        return self.metrics.get(name)

    def list_metric_summaries(self) -> list[dict[str, Any]]:
        return [
            {
                "name": m.name,
                "description": m.description,
                "allowed_dimensions": list(m.allowed_dimensions),
                "allowed_scopes": list(m.allowed_scopes),
                "empty_live_ok": m.empty_live_ok,
                "synonyms": list(m.synonyms),
            }
            for m in self.metrics.values()
            if m.certified
        ]

    def match_metric_by_synonym(self, question: str) -> MetricDef | None:
        """Deterministic synonym match (longest synonym wins)."""
        q = question.lower()
        best: MetricDef | None = None
        best_len = 0
        for m in self.metrics.values():
            if not m.certified:
                continue
            for syn in m.synonyms:
                s = syn.lower().strip()
                if len(s) >= 4 and s in q and len(s) > best_len:
                    best = m
                    best_len = len(s)
            # also match metric name tokens
            name_tok = m.name.replace("_", " ")
            if name_tok in q and len(name_tok) > best_len:
                best = m
                best_len = len(name_tok)
        return best


def _default_semantic_dir(settings: Settings) -> Path:
    raw = (settings.semantic_layer_dir or "").strip()
    if raw:
        p = Path(raw)
        if p.is_dir():
            return p
        backend = Path(__file__).resolve().parent.parent.parent
        cand = backend / raw
        if cand.is_dir():
            return cand
    return Path(__file__).resolve().parent.parent.parent / "config" / "semantic"


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Semantic YAML must be a mapping: {path}")
    return data


def load_semantic_catalog(settings: Settings | None = None) -> SemanticCatalog:
    settings = settings or Settings()
    root = _default_semantic_dir(settings)

    ent_raw = _load_yaml(root / "entities.yaml")
    dim_raw = _load_yaml(root / "dimensions.yaml")
    rel_raw = _load_yaml(root / "relationships.yaml")
    rules_raw = _load_yaml(root / "rules.yaml")

    entities: dict[str, EntityDef] = {}
    for name, body in (ent_raw.get("entities") or {}).items():
        entities[name] = EntityDef(
            name=name,
            table=body["table"],
            alias=body.get("alias", name[:2]),
            primary_key=body.get("primary_key"),
            tenant_column=body.get("tenant_column"),
            soft_delete_column=body.get("soft_delete_column"),
            portfolio_column=body.get("portfolio_column"),
            shared_catalog=bool(body.get("shared_catalog", False)),
            notes=str(body.get("notes") or ""),
            description=str(body.get("description") or ""),
        )

    dimensions: dict[str, DimensionDef] = {}
    for name, body in (dim_raw.get("dimensions") or {}).items():
        cols = body.get("columns") or []
        if isinstance(cols, str):
            cols = [cols]
        dimensions[name] = DimensionDef(
            name=name,
            entity=body.get("entity", ""),
            description=str(body.get("description") or ""),
            column=body.get("column"),
            columns=tuple(cols),
            output_alias=body.get("output_alias"),
            notes=str(body.get("notes") or ""),
        )

    relationships: dict[str, RelationshipDef] = {}
    for body in rel_raw.get("relationships") or []:
        relationships[body["name"]] = RelationshipDef(
            name=body["name"],
            from_entity=body["from_entity"],
            to_entity=body["to_entity"],
            join_on=body.get("join_on") or body.get("on") or "",
            join_type=body.get("join_type", "INNER"),
            notes=str(body.get("notes") or ""),
        )

    metrics: dict[str, MetricDef] = {}
    metrics_dir = root / "metrics"
    if metrics_dir.is_dir():
        for path in sorted(metrics_dir.glob("*.yaml")):
            body = _load_yaml(path)
            if not body.get("name"):
                continue
            metrics[body["name"]] = MetricDef(
                name=body["name"],
                description=str(body.get("description") or ""),
                compiler_key=str(body.get("compiler_key") or body["name"]),
                formula=str(body.get("formula") or ""),
                source_entities=tuple(body.get("source_entities") or []),
                required_joins=tuple(body.get("required_joins") or []),
                allowed_dimensions=tuple(body.get("allowed_dimensions") or []),
                default_dimensions=tuple(body.get("default_dimensions") or []),
                default_scope=str(body.get("default_scope") or "live"),
                allowed_scopes=tuple(body.get("allowed_scopes") or ["live"]),
                empty_live_ok=bool(body.get("empty_live_ok", False)),
                empty_live_ok_reason=str(body.get("empty_live_ok_reason") or ""),
                synonyms=tuple(body.get("synonyms") or []),
                verified_goldens=tuple(body.get("verified_goldens") or []),
                certified=bool(body.get("certified", True)),
                intent=str(body.get("intent") or "ANALYTICAL"),
                notes=str(body.get("notes") or ""),
            )

    return SemanticCatalog(
        version=int(ent_raw.get("version") or 1),
        schema_source=str(ent_raw.get("schema_source") or ""),
        entities=entities,
        dimensions=dimensions,
        relationships=relationships,
        metrics=metrics,
        rules=rules_raw.get("rules") or {},
        ambiguities=list(rules_raw.get("ambiguities") or []),
    )


_CATALOG: SemanticCatalog | None = None


def get_semantic_catalog(settings: Settings | None = None, *, reload: bool = False) -> SemanticCatalog:
    global _CATALOG
    if _CATALOG is None or reload:
        _CATALOG = load_semantic_catalog(settings)
    return _CATALOG
