"""RBAC table allowlist helpers (no database)."""

from __future__ import annotations

import pytest

from app.rbac import (
    load_rbac_table_policy,
    parse_rbac_policy_document,
    rbac_violation_detail,
    referenced_tables,
    union_allowed_tables,
)
from app.settings import Settings


@pytest.mark.parametrize(
    ("sql", "lower_names"),
    [
        ("SELECT * FROM dbo.Project WHERE OrganizationID = 1", ("project",)),
        (
            "SELECT r.RiskID FROM dbo.RaidRisk r "
            "INNER JOIN dbo.Project p ON p.ProjectID = r.ProjectID WHERE p.OrganizationID = 1",
            ("raidrisk", "project"),
        ),
        ("SELECT * FROM dbo.[Project] WHERE OrganisationID = 7", ("project",)),
    ],
)
def test_referenced_tables(sql: str, lower_names: tuple[str, ...]) -> None:
    assert set(referenced_tables(sql)) == set(lower_names)


def test_union_allowed_roles() -> None:
    policy = {
        "pm": frozenset({"project", "raidrisk"}),
        "viewer": frozenset({"project"}),
    }
    assert union_allowed_tables(policy, {"pm", "viewer"}) == frozenset({"project", "raidrisk"})
    assert union_allowed_tables(policy, {"viewer"}) == frozenset({"project"})
    assert union_allowed_tables(policy, {"unknown"}) == frozenset()


def test_rbac_blocks_forbidden_table() -> None:
    policy = {"viewer": frozenset({"project", "organisation"})}
    sql = "SELECT * FROM dbo.RaidRisk WHERE OrganizationID = 7"
    msg = rbac_violation_detail(sql, policy, {"viewer"})
    assert msg is not None
    assert "raidrisk" in msg.lower()


def test_rbac_allows_when_tables_in_allowlist() -> None:
    policy = {"viewer": frozenset({"project", "organisation"})}
    sql = "SELECT * FROM dbo.Project WHERE OrganizationID = 7"
    assert rbac_violation_detail(sql, policy, {"viewer"}) is None


def test_rbac_unknown_roles() -> None:
    policy = {"viewer": frozenset({"project"})}
    sql = "SELECT * FROM dbo.Project WHERE OrganizationID = 7"
    msg = rbac_violation_detail(sql, policy, {"guest"})
    assert msg is not None
    assert "matches" in msg.lower() or "roles" in msg.lower()


def test_parse_tiered_policy() -> None:
    policy = parse_rbac_policy_document(
        {
            "tiers": {"tasks": ["Project"], "full": ["Project", "ProjectCost"]},
            "roles": {"electrician": "tasks", "Project Manager": "full"},
        }
    )
    assert policy["electrician"] == frozenset({"project"})
    assert "projectcost" in policy["project manager"]


def test_shipped_ezps_role_policy_loads() -> None:
    settings = Settings(rbac_table_policy_file="config/rbac_table_policy.json")
    policy = load_rbac_table_policy(settings)
    assert policy is not None
    assert "projectcost" in policy["project manager"]
    assert "projectcost" not in policy["electrician"]
    assert "projectcost" in policy["system admin"]
    sql = "SELECT * FROM dbo.ProjectCost pc JOIN dbo.Project p ON p.ProjectID = pc.ProjectID"
    assert rbac_violation_detail(sql, policy, {"electrician"}) is not None
    assert rbac_violation_detail(sql, policy, {"project manager"}) is None
