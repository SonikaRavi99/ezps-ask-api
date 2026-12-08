"""PermissionValue (RolePermission) → table allowlist."""

from __future__ import annotations

from app.permission_map import tables_for_permission_values


def test_project_cost_view_allows_cost_tables() -> None:
    tables = tables_for_permission_values(["Permissions.ProjectCost.View"])
    assert "projectcost" in tables
    assert "organisation" in tables  # always


def test_my_tasks_only_excludes_project_cost() -> None:
    tables = tables_for_permission_values(
        [
            "Permissions.MyTasks.View",
            "Permissions.Tooltips.View",
            "Permissions.UserGuide.View",
        ]
    )
    assert "projectphasetask" in tables
    assert "projectcost" not in tables


def test_pm_style_union_includes_raid_and_cost() -> None:
    tables = tables_for_permission_values(
        [
            "Permissions.Raid.View",
            "Permissions.ProjectCost.View",
            "Permissions.InflightPortfolio.View",
        ]
    )
    assert {"raidrisk", "projectcost", "project"} <= tables
