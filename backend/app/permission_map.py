"""Map EZPS RolePermission modules (screens) onto dbo tables used by NL→SQL."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

_BACKEND = Path(__file__).resolve().parent.parent
_DEFAULT_MAP = _BACKEND / "config" / "permission_table_map.json"


def _normalize_table_name(name: str) -> str:
    return name.replace("[", "").replace("]", "").strip().lower()


def _module_from_permission_value(value: str) -> str | None:
    """Permissions.ProjectCost.View -> ProjectCost."""
    raw = (value or "").strip()
    if not raw:
        return None
    parts = raw.split(".")
    if len(parts) >= 2 and parts[0].lower() == "permissions":
        return parts[1]
    return parts[0] if parts else None


@lru_cache(maxsize=4)
def load_permission_table_map(path: str | None = None) -> dict[str, Any]:
    p = Path(path) if path else _DEFAULT_MAP
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("permission_table_map must be a JSON object")
    always = {_normalize_table_name(t) for t in data.get("always") or [] if isinstance(t, str)}
    modules: dict[str, frozenset[str]] = {}
    raw_modules = data.get("modules") or {}
    if not isinstance(raw_modules, dict):
        raise ValueError("permission_table_map.modules must be an object")
    for name, tables in raw_modules.items():
        if not isinstance(name, str) or not isinstance(tables, list):
            continue
        modules[name.strip().lower()] = frozenset(
            _normalize_table_name(t) for t in tables if isinstance(t, str) and t.strip()
        )
    return {"always": frozenset(always), "modules": modules}


def tables_for_permission_values(values: list[str], *, map_path: str | None = None) -> frozenset[str]:
    cfg = load_permission_table_map(map_path)
    allowed: set[str] = set(cfg["always"])
    modules: dict[str, frozenset[str]] = cfg["modules"]
    for value in values:
        module = _module_from_permission_value(value)
        if not module:
            continue
        extra = modules.get(module.lower())
        if extra:
            allowed |= set(extra)
    return frozenset(allowed)
