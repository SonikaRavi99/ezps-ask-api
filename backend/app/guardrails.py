import re

import sqlglot
from sqlglot import exp

FORBIDDEN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|CREATE|TRUNCATE|EXEC|EXECUTE|GRANT|REVOKE|SHUTDOWN|BACKUP|RESTORE)\b",
    re.IGNORECASE,
)


def _strip_sql(sql: str) -> str:
    raw = sql.strip()
    if not raw:
        raise ValueError("Empty SQL")
    if ";" in raw.rstrip(";"):
        raise ValueError("Multiple statements are not allowed")
    if FORBIDDEN.search(raw):
        raise ValueError("Only read-only SELECT queries are allowed")
    return raw


def _org_column_name(col: exp.Column) -> str:
    n = col.name or ""
    return n.replace("[", "").replace("]", "").lower()


def _is_org_column(col: exp.Expression) -> bool:
    return isinstance(col, exp.Column) and _org_column_name(col) in (
        "organizationid",
        "organisationid",
    )


def _literal_positive_int(node: exp.Expression) -> int | None:
    if isinstance(node, exp.Literal):
        try:
            v = int(str(node.this).strip())
            return v if v >= 1 else None
        except ValueError:
            return None
    return None


def _eq_binds_org(eq: exp.EQ, organization_id: int) -> bool:
    a, b = eq.this, eq.expression
    for col_side, other in (a, b), (b, a):
        if _is_org_column(col_side):
            n = _literal_positive_int(other)
            if n == organization_id:
                return True
    return False


def _in_binds_org(node: exp.In, organization_id: int) -> bool:
    if not _is_org_column(node.this):
        return False
    for x in node.expressions:
        if _literal_positive_int(x) == organization_id:
            return True
    return False


def _ast_has_tenant_predicate(root: exp.Expression, organization_id: int) -> bool:
    for node in root.walk():
        if isinstance(node, exp.EQ) and _eq_binds_org(node, organization_id):
            return True
        if isinstance(node, exp.In) and _in_binds_org(node, organization_id):
            return True
    return False


def validate_sql_guardrails(sql: str, organization_id: int) -> None:
    """
    Single parse: allow only one top-level SELECT (no UNION), and require at least one
    AST predicate binding OrganizationID / OrganisationID to this tenant's literal value.
    """
    raw = _strip_sql(sql)
    try:
        parsed = sqlglot.parse_one(raw, read="tsql")
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"SQL parse error: {e}") from e

    if not isinstance(parsed, exp.Select):
        raise ValueError("Only a single SELECT statement is allowed (no UNION/CTE-only top level)")

    if not _ast_has_tenant_predicate(parsed, organization_id):
        raise ValueError(
            "Generated SQL must include a tenant filter: "
            f"OrganizationID = {organization_id} or OrganisationID = {organization_id} "
            "(or IN containing that value) in the query."
        )
