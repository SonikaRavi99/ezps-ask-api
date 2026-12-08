"""Resolve an employee identifier to EZPS organisation (subscriber) context."""

from __future__ import annotations

from dataclasses import dataclass

from app.db import run_query_with_params
from app.settings import Settings


@dataclass(frozen=True)
class EmployeeOrgMatch:
    """One row explaining how the employee id mapped to a tenant."""

    organization_id: int
    organization_name: str
    match_source: str
    user_id: int | None
    username: str | None
    full_name: str | None
    user_role_id: int | None
    user_role_name: str | None
    personnel_id: int | None
    personnel_number: str | None
    personnel_name: str | None


def _user_select_prefix() -> str:
    return """
SELECT TOP (?)
    u.UserID,
    u.Username,
    u.FullName,
    u.OrganisationID,
    o.OrganizationName,
    u.UserRoleID,
    ur.UserRoleName
FROM dbo.[User] AS u
INNER JOIN dbo.Organisation AS o
    ON o.OrganisationID = u.OrganisationID
    AND o.IsDeleted = 0
LEFT JOIN dbo.UserRole AS ur
    ON ur.UserRoleID = u.UserRoleID
WHERE u.IsDeleted = 0
"""


def _row_to_user_match(r: tuple, match_source: str) -> EmployeeOrgMatch:
    user_id = int(r[0]) if r[0] is not None else None
    username = str(r[1]) if r[1] is not None else None
    full_name = str(r[2]) if r[2] is not None else None
    org_id = int(r[3])
    org_name = str(r[4]) if r[4] is not None else ""
    role_id = int(r[5]) if r[5] is not None else None
    role_name = str(r[6]) if r[6] is not None else None
    return EmployeeOrgMatch(
        organization_id=org_id,
        organization_name=org_name,
        match_source=match_source,
        user_id=user_id,
        username=username,
        full_name=full_name,
        user_role_id=role_id,
        user_role_name=role_name,
        personnel_id=None,
        personnel_number=None,
        personnel_name=None,
    )


def find_users_by_login(settings: Settings, login: str, *, max_rows: int = 5) -> list[EmployeeOrgMatch]:
    """Match IdP email / UPN / username to dbo.[User] (Email1, Email2, Username)."""
    emp = login.strip()
    if not emp:
        return []
    prefix = _user_select_prefix()
    q = prefix + """
  AND (
        LOWER(LTRIM(RTRIM(u.Email1))) = LOWER(LTRIM(RTRIM(?)))
     OR LOWER(LTRIM(RTRIM(u.Email2))) = LOWER(LTRIM(RTRIM(?)))
     OR LOWER(LTRIM(RTRIM(u.Username))) = LOWER(LTRIM(RTRIM(?)))
  )
ORDER BY u.UserID
"""
    _, rows = run_query_with_params(
        settings, q, [max_rows, emp, emp, emp], max_rows=max_rows
    )
    return [_row_to_user_match(r, "User.login") for r in rows]


def resolve_employee_id(settings: Settings, employee_id: str, *, max_rows: int = 20) -> list[EmployeeOrgMatch]:
    """
    Match employee_id against dbo.[User] and dbo.ProjectPersonnel.

    User lookups (in order when applicable):
      - UserID (numeric string)
      - Username (exact, case-insensitive)
      - FullName (exact, then contains for terms of length >= 3)
    Personnel:
      - ProjectPersonnel.PersonnelNumber (exact, case-insensitive)
    """
    emp = employee_id.strip()
    if not emp:
        return []

    matches: list[EmployeeOrgMatch] = []
    seen_users: set[tuple[str, int, int]] = set()
    seen_pp: set[tuple[str, int]] = set()

    def add_user_match(m: EmployeeOrgMatch) -> None:
        if m.user_id is None:
            return
        key = ("u", m.organization_id, m.user_id)
        if key in seen_users:
            return
        seen_users.add(key)
        matches.append(m)

    prefix = _user_select_prefix()
    budget = max_rows

    if emp.isdigit():
        q = prefix + "  AND u.UserID = ?\nORDER BY u.UserID"
        _, user_rows = run_query_with_params(settings, q, [budget, int(emp)], max_rows=budget)
        for r in user_rows:
            add_user_match(_row_to_user_match(r, "User.UserID"))

    remaining = max(0, max_rows - len(matches))
    if remaining > 0:
        q = prefix + """
  AND (
        u.Username = ?
     OR LOWER(LTRIM(RTRIM(u.Username))) = LOWER(LTRIM(RTRIM(?)))
  )
ORDER BY u.UserID
"""
        _, user_rows = run_query_with_params(
            settings, q, [remaining, emp, emp], max_rows=remaining
        )
        for r in user_rows:
            add_user_match(_row_to_user_match(r, "User.Username"))

    remaining = max(0, max_rows - len(matches))
    if remaining > 0:
        q = prefix + """
  AND (
        u.FullName = ?
     OR LOWER(LTRIM(RTRIM(u.FullName))) = LOWER(LTRIM(RTRIM(?)))
  )
ORDER BY u.UserID
"""
        _, user_rows = run_query_with_params(
            settings, q, [remaining, emp, emp], max_rows=remaining
        )
        for r in user_rows:
            add_user_match(_row_to_user_match(r, "User.FullName"))

    remaining = max(0, max_rows - len(matches))
    if remaining > 0 and len(emp) >= 3:
        pattern = f"%{emp}%"
        q = prefix + """
  AND (
        u.FullName LIKE ?
     OR LOWER(u.FullName) LIKE LOWER(?)
  )
ORDER BY u.FullName, u.UserID
"""
        _, user_rows = run_query_with_params(
            settings, q, [remaining, pattern, pattern], max_rows=remaining
        )
        for r in user_rows:
            add_user_match(_row_to_user_match(r, "User.FullName contains"))

    remaining = max(0, max_rows - len(matches))
    if remaining <= 0:
        return matches

    q_pp = """
SELECT TOP (?)
    pp.PersonalID,
    pp.PersonnelNumber,
    pp.PersonnelName,
    pp.OrganizationID,
    o.OrganizationName
FROM dbo.ProjectPersonnel AS pp
INNER JOIN dbo.Organisation AS o
    ON o.OrganisationID = pp.OrganizationID
    AND o.IsDeleted = 0
WHERE pp.IsDeleted = 0
  AND (
        pp.PersonnelNumber = ?
     OR LOWER(LTRIM(RTRIM(pp.PersonnelNumber))) = LOWER(LTRIM(RTRIM(?)))
  )
ORDER BY pp.PersonalID
"""
    _, pp_rows = run_query_with_params(
        settings,
        q_pp,
        [remaining, emp, emp],
        max_rows=remaining,
    )
    for r in pp_rows:
        pid = int(r[0]) if r[0] is not None else None
        if pid is None:
            continue
        key = ("p", pid)
        if key in seen_pp:
            continue
        seen_pp.add(key)
        pnum = str(r[1]) if r[1] is not None else None
        pname = str(r[2]) if r[2] is not None else None
        org_id = int(r[3])
        org_name = str(r[4]) if r[4] is not None else ""
        matches.append(
            EmployeeOrgMatch(
                organization_id=org_id,
                organization_name=org_name,
                match_source="ProjectPersonnel.PersonnelNumber",
                user_id=None,
                username=None,
                full_name=None,
                user_role_id=None,
                user_role_name=None,
                personnel_id=pid,
                personnel_number=pnum,
                personnel_name=pname,
            )
        )

    return matches
