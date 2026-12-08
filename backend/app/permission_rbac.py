"""Load table allowlists from dbo.RolePermission (EZPS screen grants)."""

from __future__ import annotations

from app.db import run_query_with_params
from app.permission_map import tables_for_permission_values
from app.settings import Settings

_PERM_SQL = """
SELECT DISTINCT rp.PermissionValue
FROM dbo.RolePermission AS rp
WHERE rp.RoleId = ?
  AND (
        rp.OrganisationId = ?
        OR (
            rp.OrganisationId IS NULL
            AND NOT EXISTS (
                SELECT 1
                FROM dbo.RolePermission AS x
                WHERE x.RoleId = rp.RoleId
                  AND x.OrganisationId = ?
            )
        )
      )
"""


def permission_values_for_role(
    settings: Settings,
    *,
    role_id: int,
    organization_id: int,
) -> list[str]:
    cols, rows = run_query_with_params(
        settings,
        _PERM_SQL,
        [role_id, organization_id, organization_id],
        max_rows=2000,
    )
    del cols
    return [str(r[0]) for r in rows if r and r[0]]


def allowed_tables_from_rolepermission(
    settings: Settings,
    *,
    role_id: int,
    organization_id: int,
) -> frozenset[str]:
    values = permission_values_for_role(
        settings, role_id=role_id, organization_id=organization_id
    )
    return tables_for_permission_values(values)
