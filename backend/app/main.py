from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPAuthorizationCredentials
from jose import jwt
from langchain_google_genai.chat_models import ChatGoogleGenerativeAIError
from openai import APIError, AuthenticationError, RateLimitError
from pydantic import BaseModel, Field

from app.audit import audit_ask_span
from app.auth import (
    auth_requires_jwt,
    decode_bearer_organization_id,
    decode_bearer_roles,
    enforce_required_roles,
    resolve_principal,
    security,
)
from app.db import run_query
from app.employee_resolve import resolve_employee_id
from app.governance_sql import risk_score_alias, risk_scale_where_clause
from app.governance_warnings import governance_repair_reason, warnings_for_ask
from app.guardrails import validate_sql_guardrails
from app.permission_rbac import allowed_tables_from_rolepermission
from app.llm_http import raise_http_for_llm
from app.nl2sql import (
    effective_governance_test_scope_hint,
    enrich_db_error_for_repair,
)
from app.pipeline import resolve_sql_for_question
from app.settings import Settings, get_settings
from app.summarize import generate_result_summary
from app.rbac import load_rbac_table_policy, rbac_violation_detail, union_allowed_tables
from app.tenant_scope import enforce_ask_organization_allowed, parse_allowed_organization_ids

app = FastAPI(title="EZPS NL-to-SQL (dev)", version="0.10.0")


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000)
    # Legacy (dev): required when JWT_SECRET is unset. Omit when using Bearer token auth.
    organization_id: int | None = Field(default=None, ge=1)
    # Legacy (dev only): comma-separated roles when RBAC_TABLE_POLICY_FILE is set but JWT is off.
    # In production, prefer JWT role claims instead of trusting the client body.
    effective_role: str | None = Field(
        default=None,
        max_length=500,
        description="When RBAC_TABLE_POLICY_FILE is enabled and JWT_SECRET is empty, optional roles (e.g. pm,analyst).",
    )
    # One extra LLM call after a successful query: plain-language summary in the same response.
    include_summary: bool = False


class DevTokenRequest(BaseModel):
    organization_id: int = Field(..., ge=1)
    role: str | None = Field(
        default=None,
        description="Optional role claim for local RBAC testing (used when JWT_ROLE_CLAIM is configured).",
    )


class ResolveEmployeeRequest(BaseModel):
    employee_id: str = Field(
        ...,
        min_length=1,
        max_length=120,
        description=(
            "App user id (numeric), Username, FullName, or ProjectPersonnel.PersonnelNumber."
        ),
    )


class EmployeeOrgMatchResponse(BaseModel):
    organization_id: int
    organization_name: str
    match_source: str
    user_id: int | None = None
    username: str | None = None
    full_name: str | None = None
    user_role_id: int | None = None
    user_role_name: str | None = Field(
        default=None,
        description="EZPS app role from dbo.User.UserRoleID → dbo.UserRole (for RBAC mapping).",
    )
    personnel_id: int | None = None
    personnel_number: str | None = None
    personnel_name: str | None = None


class ResolveEmployeeResponse(BaseModel):
    matches: list[EmployeeOrgMatchResponse]
    match_count: int


class AskResponse(BaseModel):
    sql: str
    columns: list[str]
    rows: list[list]
    row_count: int
    attempts: int = Field(
        ...,
        ge=1,
        description="How many LLM generations ran for this answer (1 = first try succeeded; certified path may be 1 with 0 LLM SQL gens).",
    )
    summary: str | None = Field(
        default=None,
        description="Present when include_summary was true and summarization succeeded.",
    )
    summary_error: str | None = Field(
        default=None,
        description="Present when include_summary was true but summarization failed (SQL result still valid).",
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Heuristic governance hints when SQL may not match the question (e.g. missing RaidIssue).",
    )
    certification: str = Field(
        default="exploratory",
        description="'certified' when SQL came from the semantic compiler; otherwise 'exploratory'.",
    )
    interpreted_metric: str | None = Field(
        default=None,
        description="Semantic metric name when certified (or best-effort from planner).",
    )
    interpreted_intent: str | None = Field(
        default=None,
        description="Planner intent: SIMPLE | JOIN | GOVERNANCE | ANALYTICAL | UNKNOWN.",
    )
    execution_path: str | None = Field(
        default=None,
        description="semantic_compiler | exploratory_nl2sql",
    )
    empty_live_ok: bool = Field(
        default=False,
        description="When true, an empty live result is a valid answer (do not broaden to archive).",
    )
    query_plan: dict | None = Field(
        default=None,
        description="Structured query plan from the planner (interpretation only).",
    )


class SummarizeRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000)
    sql: str = Field(..., max_length=12000)
    columns: list[str] = Field(..., max_length=200)
    rows: list[list] = Field(..., max_length=2000)


class SummarizeResponse(BaseModel):
    summary: str = Field(..., description="Plain-language explanation of the result set.")


class ClientConfigResponse(BaseModel):
    """Non-secret flags for the browser test UI (JWT vs legacy fields)."""

    jwt_required: bool
    role_filtering_enabled: bool
    dev_token_available: bool
    auth_mode: str = "legacy"
    rbac_source: str = "none"
    schema_source: str = "csv"
    schema_slice_enabled: bool
    schema_slice_mode: str | None = None
    ask_allowed_organization_ids: list[int] = Field(
        default_factory=list,
        description="When non-empty, only these organisation IDs may call POST /api/ask (governance slice).",
    )
    ask_scope_configuration_error: str | None = Field(
        default=None,
        description="Set when ASK_ALLOWED_ORGANIZATION_IDS is malformed in server config.",
    )
    governance_scope_hint_configured: bool = Field(
        default=False,
        description="True when GOVERNANCE_TEST_SCOPE_HINT is set (extra NL→SQL instructions).",
    )
    governance_scope_hint_active: bool = Field(
        default=False,
        description="True when any governance scope hint is active (env text and/or hint file).",
    )
    rbac_table_policy_active: bool = Field(
        default=False,
        description="True when RBAC_TABLE_POLICY_FILE is set and the policy JSON loads correctly.",
    )
    rbac_table_policy_error: str | None = Field(
        default=None,
        description="Set when RBAC_TABLE_POLICY_FILE points to a missing or invalid file.",
    )


def _client_allowed_org_ids(settings: Settings) -> tuple[list[int], str | None]:
    try:
        allowed = parse_allowed_organization_ids(settings)
    except ValueError as e:
        return [], str(e)
    if allowed is None:
        return [], None
    return sorted(allowed), None


def _rbac_policy_client_status(settings: Settings) -> tuple[bool, str | None]:
    source = settings.rbac_source.strip().lower()
    if source == "database":
        return True, None
    raw = settings.rbac_table_policy_file.strip()
    if source == "file" or raw:
        try:
            policy = load_rbac_table_policy(settings)
            if policy is None:
                return False, None
            return True, None
        except ValueError as e:
            return False, str(e)
    return False, None


def _resolve_ask_roles(
    settings: Settings,
    body: AskRequest,
    credentials: HTTPAuthorizationCredentials | None,
) -> set[str]:
    if settings.jwt_secret:
        return decode_bearer_roles(credentials, settings)
    if body.effective_role:
        return {x.strip().lower() for x in body.effective_role.split(",") if x.strip()}
    return set()


def settings_dep() -> Settings:
    return get_settings()


@app.get("/")
def root() -> dict[str, str]:
    """
    There is no HTML homepage; use /docs for Swagger UI.
    A 404 on GET / alone usually means someone opened http://127.0.0.1:8000/ in a browser.
    """
    return {
        "service": "EZPS NL-to-SQL (dev)",
        "docs": "/docs",
        "test_ui": "/ui/",
        "health": "/health",
        "db_smoke": "/db-smoke",
        "risk_profile": "/risk-profile",
        "ask": "POST /api/ask",
        "summarize": "POST /api/summarize",
        "auth": "Bearer JWT when AUTH_MODE=jwt (IdP); else organization_id in JSON body (legacy)",
        "resolve_employee": "POST /api/auth/resolve-employee",
    }


@app.get("/api/config/client", response_model=ClientConfigResponse)
def client_config(settings: Settings = Depends(settings_dep)) -> ClientConfigResponse:
    ids, err = _client_allowed_org_ids(settings)
    rbac_active, rbac_err = _rbac_policy_client_status(settings)
    return ClientConfigResponse(
        jwt_required=auth_requires_jwt(settings) or bool(settings.jwt_secret),
        role_filtering_enabled=bool(settings.jwt_secret and settings.jwt_required_roles.strip()),
        dev_token_available=bool(settings.dev_jwt_endpoint and settings.jwt_secret),
        auth_mode=settings.auth_mode.strip().lower() or "legacy",
        rbac_source=settings.rbac_source.strip().lower() or "none",
        schema_source=settings.schema_source.strip().lower() or "csv",
        schema_slice_enabled=bool(settings.schema_slice_enabled),
        schema_slice_mode=settings.schema_slice_mode if settings.schema_slice_enabled else None,
        ask_allowed_organization_ids=ids,
        ask_scope_configuration_error=err,
        governance_scope_hint_configured=bool(settings.governance_test_scope_hint.strip()),
        governance_scope_hint_active=bool(effective_governance_test_scope_hint(settings).strip()),
        rbac_table_policy_active=rbac_active,
        rbac_table_policy_error=rbac_err,
    )


@app.get("/health")
def health(settings: Settings = Depends(settings_dep)) -> dict[str, str]:
    return {"status": "ok", "database": settings.mssql_database or "(unset)"}


@app.get("/db-smoke")
def db_smoke(settings: Settings = Depends(settings_dep)) -> dict[str, str]:
    if not settings.mssql_database:
        raise HTTPException(status_code=400, detail="MSSQL_DATABASE is not configured")
    cols, rows = run_query(settings, "SELECT 1 AS ok", max_rows=1)
    return {"ok": str(rows[0][0]) if rows else "no rows", "columns": str(cols)}


@app.get("/risk-profile")
def risk_profile(settings: Settings = Depends(settings_dep)) -> dict[str, object]:
    """
    Debug endpoint: inspect live RaidRisk scales/codings so governance thresholds stay data-driven.
    """
    if not settings.mssql_database:
        raise HTTPException(status_code=400, detail="MSSQL_DATABASE is not configured")

    q_likelihood = (
        "SELECT DISTINCT Likelihood "
        "FROM dbo.RaidRisk WHERE IsDeleted = 0 AND Likelihood IS NOT NULL ORDER BY Likelihood"
    )
    q_impact = (
        "SELECT DISTINCT Impact "
        "FROM dbo.RaidRisk WHERE IsDeleted = 0 AND Impact IS NOT NULL ORDER BY Impact"
    )
    q_status = (
        "SELECT DISTINCT Status "
        "FROM dbo.RaidRisk WHERE IsDeleted = 0 AND Status IS NOT NULL ORDER BY Status"
    )
    q_summary = """
SELECT
    COUNT(*) AS total_rows,
    SUM(CASE WHEN Status = 1 THEN 1 ELSE 0 END) AS rows_status_1,
    SUM(CASE WHEN DateClosed IS NULL THEN 1 ELSE 0 END) AS rows_dateclosed_null,
    SUM(CASE WHEN LTRIM(RTRIM(ISNULL(DateClosed, ''))) = '' THEN 1 ELSE 0 END) AS rows_dateclosed_blank_or_null
FROM dbo.RaidRisk
WHERE IsDeleted = 0
"""
    score_expr = risk_score_alias("r")
    scale_filter = risk_scale_where_clause(settings, "r")
    q_scores = f"""
SELECT TOP ({settings.risk_priority_top_n})
    {score_expr} AS risk_score,
    COUNT(*) AS cnt
FROM dbo.RaidRisk AS r
WHERE r.IsDeleted = 0
  AND r.Likelihood IS NOT NULL
  AND r.Impact IS NOT NULL
  AND {scale_filter}
GROUP BY {score_expr}
ORDER BY risk_score DESC
"""

    try:
        _, likelihood_rows = run_query(settings, q_likelihood, max_rows=100)
        _, impact_rows = run_query(settings, q_impact, max_rows=100)
        _, status_rows = run_query(settings, q_status, max_rows=100)
        summary_cols, summary_rows = run_query(settings, q_summary, max_rows=1)
        score_cols, score_rows = run_query(settings, q_scores, max_rows=20)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Risk profile query failed: {e}") from e

    summary = dict(zip(summary_cols, list(summary_rows[0]))) if summary_rows else {}
    score_distribution = [dict(zip(score_cols, list(r))) for r in score_rows]

    return {
        "configured_defaults": {
            "risk_open_status_value": settings.risk_open_status_value,
            "risk_priority_top_n": settings.risk_priority_top_n,
            "risk_high_score_threshold": settings.risk_high_score_threshold,
        },
        "observed_values": {
            "likelihood_distinct": [int(r[0]) for r in likelihood_rows if r and r[0] is not None],
            "impact_distinct": [int(r[0]) for r in impact_rows if r and r[0] is not None],
            "status_distinct": [int(r[0]) for r in status_rows if r and r[0] is not None],
        },
        "summary_counts": summary,
        "score_distribution_top": score_distribution,
        "notes": [
            "Use this endpoint to validate/open-close and score thresholds after data model changes.",
            "Adjust RISK_OPEN_STATUS_VALUE, RISK_PRIORITY_TOP_N, and RISK_HIGH_SCORE_THRESHOLD in .env if needed.",
        ],
    }


def _resolve_organization_id(
    settings: Settings,
    body: AskRequest,
    credentials: HTTPAuthorizationCredentials | None,
) -> int:
    if settings.jwt_secret:
        if body.organization_id is not None:
            raise HTTPException(
                status_code=400,
                detail="Do not send organization_id in the body when JWT_SECRET is set; "
                "tenant comes from the Bearer token.",
            )
        enforce_required_roles(credentials, settings)
        return decode_bearer_organization_id(credentials, settings)
    if body.organization_id is None:
        raise HTTPException(
            status_code=400,
            detail="organization_id is required in the JSON body when AUTH_MODE is legacy.",
        )
    return body.organization_id


@app.post("/api/auth/dev-token")
def dev_token(
    body: DevTokenRequest,
    settings: Settings = Depends(settings_dep),
) -> dict[str, str]:
    """
    Mint a short-lived HS256 JWT for local testing. Only if DEV_JWT_ENDPOINT=true.
    Never enable in production.
    """
    if not settings.dev_jwt_endpoint or auth_requires_jwt(settings):
        raise HTTPException(status_code=404, detail="Not found")
    if not settings.jwt_secret:
        raise HTTPException(
            status_code=400,
            detail="Set JWT_SECRET to use dev-token (and keep DEV_JWT_ENDPOINT=true only locally).",
        )
    enforce_ask_organization_allowed(settings, body.organization_id)
    expire = datetime.now(timezone.utc) + timedelta(hours=24)
    token = jwt.encode(
        (
            {
                settings.jwt_organization_claim: body.organization_id,
                settings.jwt_role_claim: body.role,
                "exp": int(expire.timestamp()),
            }
            if body.role
            else {
                settings.jwt_organization_claim: body.organization_id,
                "exp": int(expire.timestamp()),
            }
        ),
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    return {"access_token": token, "token_type": "bearer", "expires_in": "24h"}


@app.post("/api/auth/resolve-employee", response_model=ResolveEmployeeResponse)
def resolve_employee(
    body: ResolveEmployeeRequest,
    settings: Settings = Depends(settings_dep),
) -> ResolveEmployeeResponse:
    """
    Look up an employee identifier and return matching EZPS subscriber organisations.

    Matches dbo.[User] (UserID, Username, FullName) or dbo.ProjectPersonnel.PersonnelNumber.
    Returns organisation_id, organization_name, and user role when resolved via dbo.[User].
    Use organisation_id as legacy `organization_id` or mint a dev JWT for that tenant.
    """
    if not settings.mssql_database:
        raise HTTPException(status_code=400, detail="MSSQL_DATABASE is not configured")
    try:
        raw = resolve_employee_id(settings, body.employee_id)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(
            status_code=400,
            detail=f"resolve-employee query failed: {e}",
        ) from e
    matches = [
        EmployeeOrgMatchResponse(
            organization_id=m.organization_id,
            organization_name=m.organization_name,
            match_source=m.match_source,
            user_id=m.user_id,
            username=m.username,
            full_name=m.full_name,
            user_role_id=m.user_role_id,
            user_role_name=m.user_role_name,
            personnel_id=m.personnel_id,
            personnel_number=m.personnel_number,
            personnel_name=m.personnel_name,
        )
        for m in raw
    ]
    return ResolveEmployeeResponse(matches=matches, match_count=len(matches))


@app.post("/api/summarize", response_model=SummarizeResponse)
def summarize_results(
    body: SummarizeRequest,
    settings: Settings = Depends(settings_dep),
) -> SummarizeResponse:
    """Turn tabular SQL results into a short non-technical summary (uses same LLM as /api/ask)."""
    try:
        text = generate_result_summary(
            settings,
            question=body.question,
            sql=body.sql,
            columns=body.columns,
            rows=body.rows,
        )
    except (
        AuthenticationError,
        RateLimitError,
        APIError,
        ChatGoogleGenerativeAIError,
        RuntimeError,
        Exception,
    ) as e:
        raise_http_for_llm(e)

    return SummarizeResponse(summary=text)


@app.post("/api/ask", response_model=AskResponse)
def ask(
    body: AskRequest,
    settings: Settings = Depends(settings_dep),
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> AskResponse:
    principal = None
    if auth_requires_jwt(settings):
        if body.organization_id is not None:
            raise HTTPException(
                status_code=400,
                detail="Do not send organization_id in the body; tenant comes from the authenticated EZPS user.",
            )
        if body.effective_role:
            raise HTTPException(
                status_code=400,
                detail="Do not send effective_role; role comes from dbo.User / RolePermission.",
            )
        principal = resolve_principal(settings, credentials)
        organization_id = principal.organization_id
    else:
        organization_id = _resolve_organization_id(settings, body, credentials)
    enforce_ask_organization_allowed(settings, organization_id)
    if settings.jwt_secret and body.effective_role:
        raise HTTPException(
            status_code=400,
            detail="Do not send effective_role when JWT_SECRET is set; use the token's role claim.",
        )

    rbac_policy = None
    ask_roles: set[str] = set()
    rbac_source = settings.rbac_source.strip().lower()
    if rbac_source == "database":
        if principal is None or principal.role_id is None:
            if auth_requires_jwt(settings):
                raise HTTPException(
                    status_code=403,
                    detail="EZPS user has no UserRoleID; RolePermission cannot be applied.",
                )
        else:
            try:
                allowed = allowed_tables_from_rolepermission(
                    settings,
                    role_id=principal.role_id,
                    organization_id=organization_id,
                )
            except Exception as e:  # noqa: BLE001
                raise HTTPException(
                    status_code=500,
                    detail=f"RolePermission lookup failed: {e}",
                ) from e
            role_key = (principal.role_name or f"role:{principal.role_id}").strip().lower()
            rbac_policy = {role_key: allowed}
            ask_roles = {role_key}
    else:
        try:
            rbac_policy = load_rbac_table_policy(settings) if (
                rbac_source == "file" or settings.rbac_table_policy_file.strip()
            ) else None
        except ValueError as e:
            raise HTTPException(status_code=500, detail=str(e)) from e

        if rbac_policy is not None:
            ask_roles = _resolve_ask_roles(settings, body, credentials)
            if not ask_roles:
                raise HTTPException(
                    status_code=403,
                    detail=(
                        "Table RBAC is enabled (RBAC_TABLE_POLICY_FILE). "
                        "Use a JWT whose role claim maps to the policy, "
                        "or in legacy mode send effective_role on the JSON body (dev only)."
                    ),
                )
            if not union_allowed_tables(rbac_policy, ask_roles):
                known = ", ".join(sorted(rbac_policy.keys()))
                roles_display = ", ".join(sorted(ask_roles))
                raise HTTPException(
                    status_code=403,
                    detail=(
                        f"No RBAC allowlist matches your role(s): [{roles_display}]. "
                        f"Policy defines roles: {known}."
                    ),
                )

    with audit_ask_span(settings, organization_id, body.question) as st:
        if not settings.mssql_database:
            raise HTTPException(status_code=400, detail="MSSQL_DATABASE is not configured")

        failure_reason: str | None = None
        sql: str | None = None
        max_attempts = settings.sql_max_attempts
        empty_result_repairs_left = settings.empty_result_repair_attempts
        pipeline_meta: dict = {
            "certification": "exploratory",
            "interpreted_metric": None,
            "interpreted_intent": None,
            "execution_path": "exploratory_nl2sql",
            "empty_live_ok": False,
            "query_plan": None,
        }
        pipeline_warnings: list[str] = []
        was_certified = False

        for attempt in range(max_attempts):
            try:
                # Certified queries must not be rewritten by exploratory NL→SQL repair.
                force_exploratory = attempt > 0 and not was_certified
                resolved = resolve_sql_for_question(
                    settings,
                    body.question,
                    organization_id,
                    prior_sql=sql if (attempt and not was_certified) else None,
                    failure_reason=failure_reason if (attempt and not was_certified) else None,
                    force_exploratory=force_exploratory,
                )
                sql = resolved.sql
                pipeline_meta = resolved.response_fields()
                pipeline_warnings = list(resolved.warnings)
                if resolved.certification == "certified":
                    was_certified = True
            except (
                AuthenticationError,
                RateLimitError,
                APIError,
                ChatGoogleGenerativeAIError,
                RuntimeError,
                Exception,
            ) as e:
                raise_http_for_llm(e)

            st["sql"] = sql
            failure_reason = None

            try:
                validate_sql_guardrails(sql, organization_id)
            except ValueError as e:
                failure_reason = str(e)
                # Do not exploratory-rewrite a certified compile that failed guardrails
                if was_certified or attempt == max_attempts - 1:
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            f"{failure_reason} "
                            f"[llm_generations_used={attempt + 1} of {max_attempts}"
                            f"{'; certified' if was_certified else ''}]"
                        ),
                    ) from e
                continue

            if rbac_policy is not None:
                rbac_msg = rbac_violation_detail(sql, rbac_policy, ask_roles)
                if rbac_msg:
                    raise HTTPException(status_code=403, detail=rbac_msg)

            try:
                columns, tuples = run_query(settings, sql, max_rows=settings.max_result_rows)
            except Exception as e:  # noqa: BLE001
                failure_reason = enrich_db_error_for_repair(e)
                if was_certified or attempt == max_attempts - 1:
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            f"SQL execution failed: {e} "
                            f"[llm_generations_used={attempt + 1} of {max_attempts}"
                            f"{'; certified' if was_certified else ''}]"
                        ),
                    ) from e
                continue

            rows = [list(r) for r in tuples]
            st["row_count"] = len(rows)
            gen_used = attempt + 1
            st["attempts"] = gen_used

            # Empty result: do NOT auto-repair when certified metric allows empty live
            empty_ok = bool(pipeline_meta.get("empty_live_ok"))
            certified = pipeline_meta.get("certification") == "certified"
            if (
                len(rows) == 0
                and settings.empty_result_repair_enabled
                and empty_result_repairs_left > 0
                and attempt < max_attempts - 1
                and not empty_ok
                and not certified  # never broaden a certified empty/non-empty_ok into exploratory
            ):
                empty_result_repairs_left -= 1
                failure_reason = (
                    "The SQL executed successfully but returned zero rows. "
                    "Try one broader-but-still-tenant-scoped query that keeps the user's intent. "
                    "If exact matches are genuinely absent, return a diagnostic SELECT with grouped counts "
                    "(for example by project/phase/status/time bucket) so the answer is still informative."
                )
                continue

            summary_text: str | None = None
            summary_err: str | None = None
            gw = warnings_for_ask(body.question, sql)
            # Skip governance SQL repair for certified compiler output (definitions already applied)
            if not certified:
                repair = governance_repair_reason(gw)
                if repair and attempt < max_attempts - 1:
                    failure_reason = repair
                    continue
            else:
                gw = [
                    w
                    for w in gw
                    if "Governance:" not in w
                ] or (
                    ["Certified semantic query — empty live result is allowed."]
                    if empty_ok and len(rows) == 0
                    else []
                )

            if body.include_summary:
                try:
                    summary_text = generate_result_summary(
                        settings,
                        question=body.question,
                        sql=sql,
                        columns=columns,
                        rows=rows,
                        governance_warnings=(gw + pipeline_warnings) or None,
                    )
                    # Conversational replies stay short; do not prefix every exploratory answer.
                except (AuthenticationError, RateLimitError, APIError, ChatGoogleGenerativeAIError) as e:
                    summary_err = str(e)
                except RuntimeError as e:
                    summary_err = str(e)
                except Exception as e:  # noqa: BLE001
                    summary_err = f"summarize: {e}"

            return AskResponse(
                sql=sql,
                columns=columns,
                rows=rows,
                row_count=len(rows),
                attempts=gen_used,
                summary=summary_text,
                summary_error=summary_err,
                warnings=list(dict.fromkeys(pipeline_warnings + gw)),
                certification=str(pipeline_meta.get("certification") or "exploratory"),
                interpreted_metric=pipeline_meta.get("interpreted_metric"),
                interpreted_intent=pipeline_meta.get("interpreted_intent"),
                execution_path=pipeline_meta.get("execution_path"),
                empty_live_ok=bool(pipeline_meta.get("empty_live_ok")),
                query_plan=pipeline_meta.get("query_plan"),
            )


_STATIC_TEST_UI = Path(__file__).resolve().parent.parent / "static" / "test_ui"
if _STATIC_TEST_UI.is_dir():
    app.mount(
        "/ui",
        StaticFiles(directory=str(_STATIC_TEST_UI), html=True),
        name="test_ui",
    )
