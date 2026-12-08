"""
Table-level RBAC for generated T-SQL.

When RBAC_TABLE_POLICY_FILE is set, POST /api/ask rejects SQL that references dbo tables
not allowed for the caller's role(s). Role names are matched case-insensitively.

Policy JSON may be either:
- legacy: { "role_name": ["TableA", "TableB"], ... }
- tiers:  { "tiers": { "tasks": [...], "full": [...] }, "roles": { "Project Manager": "full" } }
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import sqlglot
from sqlglot import exp

from app.settings import Settings


def _normalize_table_name(name: str) -> str:
    return name.replace("[", "").replace("]", "").strip().lower()


def _resolve_policy_path(settings: Settings) -> Path | None:
    raw = settings.rbac_table_policy_file.strip()
    if not raw:
        return None
    p = Path(raw)
    if p.is_file():
        return p
    backend_dir = Path(__file__).resolve().parent.parent
    cand = backend_dir / raw
    if cand.is_file():
        return cand
    return None


def load_rbac_table_policy(settings: Settings) -> dict[str, frozenset[str]] | None:
    """
    Load role -> allowed table names (lowercase, no schema).
    Returns None when RBAC table policy is not configured.
    Raises ValueError when the file path is set but missing or invalid.
    """
    path = _resolve_policy_path(settings)
    if path is None:
        if settings.rbac_table_policy_file.strip():
            raise ValueError(
                f"RBAC_TABLE_POLICY_FILE is set but file not found: {settings.rbac_table_policy_file!r}"
            )
        return None
    try:
        data: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise ValueError(f"RBAC policy file is not valid JSON: {path}: {e}") from e
    return parse_rbac_policy_document(data, path=str(path))


def _table_set(tables: Any, *, path: str, label: str) -> frozenset[str]:
    if not isinstance(tables, list):
        raise ValueError(f"RBAC policy {label} must be a JSON array of table names in {path}")
    names: set[str] = set()
    for t in tables:
        if not isinstance(t, str) or not t.strip():
            raise ValueError(f"RBAC policy {label} contains an invalid table name in {path}")
        names.add(_normalize_table_name(t))
    return frozenset(names)


def parse_rbac_policy_document(data: Any, *, path: str = "<policy>") -> dict[str, frozenset[str]]:
    """Parse policy JSON into role -> allowed tables (lowercase, no schema)."""
    if not isinstance(data, dict):
        raise ValueError(f"RBAC policy must be a JSON object: {path}")

    if "tiers" in data or "roles" in data:
        tiers_raw = data.get("tiers")
        roles_raw = data.get("roles")
        if not isinstance(tiers_raw, dict) or not isinstance(roles_raw, dict):
            raise ValueError(
                f"RBAC tiered policy needs object keys 'tiers' and 'roles' in {path}"
            )
        tiers: dict[str, frozenset[str]] = {}
        for tier_name, tables in tiers_raw.items():
            if not isinstance(tier_name, str) or not tier_name.strip():
                raise ValueError(f"RBAC policy has an invalid tier name in {path}")
            tiers[tier_name.strip().lower()] = _table_set(
                tables, path=path, label=f"tier {tier_name!r}"
            )
        out: dict[str, frozenset[str]] = {}
        for role_key, spec in roles_raw.items():
            if not isinstance(role_key, str) or not role_key.strip():
                raise ValueError(f"RBAC policy has an invalid role key in {path}")
            key = role_key.strip().lower()
            if isinstance(spec, str):
                tkey = spec.strip().lower()
                if tkey not in tiers:
                    raise ValueError(
                        f"RBAC role {role_key!r} references unknown tier {spec!r} in {path}"
                    )
                out[key] = tiers[tkey]
            else:
                out[key] = _table_set(spec, path=path, label=f"role {role_key!r}")
        if not out:
            raise ValueError(f"RBAC policy 'roles' is empty in {path}")
        return out

    out = {}
    for role_key, tables in data.items():
        if not isinstance(role_key, str) or not role_key.strip():
            raise ValueError(f"RBAC policy has invalid role key in {path}")
        out[role_key.strip().lower()] = _table_set(
            tables, path=path, label=f"role {role_key!r}"
        )
    return out


def referenced_tables(sql: str) -> frozenset[str]:
    """
    Return base table names referenced in FROM / JOIN (lowercase, no schema).
    Uses sqlglot T-SQL parsing; raises ValueError on parse failure.
    """
    raw = sql.strip()
    if not raw:
        raise ValueError("Empty SQL")
    try:
        parsed = sqlglot.parse_one(raw, read="tsql")
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"RBAC SQL parse error: {e}") from e
    names: set[str] = set()
    for node in parsed.walk():
        if isinstance(node, exp.Table):
            n = node.name or ""
            if n:
                names.add(_normalize_table_name(n))
    return frozenset(names)


def union_allowed_tables(
    policy: dict[str, frozenset[str]],
    roles: set[str],
) -> frozenset[str]:
    """Union of allowlists for every role in `roles` that exists in the policy."""
    allowed: set[str] = set()
    matched_any = False
    for r in roles:
        key = r.strip().lower()
        if key in policy:
            matched_any = True
            allowed |= set(policy[key])
    if not matched_any:
        return frozenset()
    return frozenset(allowed)


def rbac_violation_detail(
    sql: str,
    policy: dict[str, frozenset[str]],
    roles: set[str],
) -> str | None:
    """
    If SQL violates table RBAC, return a human-readable reason; else None.
    """
    try:
        refs = referenced_tables(sql)
    except ValueError as e:
        return str(e)

    allowed = union_allowed_tables(policy, roles)
    if not allowed:
        known = ", ".join(sorted(policy.keys()))
        got = ", ".join(sorted(roles)) if roles else "(no roles)"
        return (
            f"No RBAC allowlist matches token roles [{got}]. "
            f"Configure policy keys for those roles (known policy roles: {known})."
        )

    forbidden = sorted(refs - allowed)
    if forbidden:
        role_note = ", ".join(sorted(r.lower() for r in roles))
        return (
            f"Table(s) not allowed for role(s) [{role_note}]: {', '.join(forbidden)}. "
            f"Allowed set for this union of roles has {len(allowed)} table(s)."
        )
    return None
