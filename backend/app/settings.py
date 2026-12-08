from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    mssql_odbc_driver: str = "ODBC Driver 18 for SQL Server"
    mssql_server: str = "localhost,1433"
    mssql_database: str = ""
    mssql_user: str = ""
    mssql_password: str = ""
    mssql_encrypt: str = "yes"
    mssql_trust_server_certificate: str = "yes"

    schema_tables_csv: Path | None = None
    golden_queries_dir: Path | None = None
    # csv = SCHEMA_TABLES_CSV file; live = INFORMATION_SCHEMA (cached to that path).
    schema_source: str = "csv"
    schema_live_ttl_seconds: int = Field(default=3600, ge=30, le=86400)

    # When True, only table/column rows relevant to the user question (+ pinned tables) are sent to the LLM.
    schema_slice_enabled: bool = False
    schema_slice_max_tables: int = Field(default=35, ge=10, le=200)
    # Comma-separated dbo table names (no schema) always included in the slice (EZPS core spine).
    schema_slice_always_tables: str = (
        "Project,Organisation,Customer,User,ProjectPhase,ProjectPhaseTask,"
        "RaidRisk,RaidIssue,RaidDependency,RaidAssumption,ProjectMilestones,ProjectMilestoneType,"
        "InventorySupplier,InventorySupplierContact,SupplierPerformanceHistory,"
        "ProjectCost,ProjectDefectSupplier,SupplierTaskRateCard,WorkOrderDetail,"
        "CR,CRDetail"
    )
    # keyword: overlap scoring; embedding: same provider as LLM (extra API calls on cache miss).
    schema_slice_mode: Literal["keyword", "embedding"] = "keyword"
    openai_embedding_model: str = "text-embedding-3-small"
    gemini_embedding_model: str = "models/text-embedding-004"

    llm_provider: str = "openai"  # openai | gemini
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: str | None = None
    # Use a current model id from https://ai.google.dev/gemini-api/docs/models
    gemini_model: str = "gemini-2.5-flash"

    max_llm_schema_chars: int = 28000
    max_llm_golden_chars: int = 16000
    max_result_rows: int = 500

    # On guardrail or SQL execution failure, retry generation up to this many times total (1 = no retry).
    sql_max_attempts: int = Field(default=3, ge=1, le=10)
    # If a query executes but returns zero rows, trigger one optional repair generation
    # asking for broader coverage or diagnostic counts.
    empty_result_repair_enabled: bool = True
    empty_result_repair_attempts: int = Field(default=1, ge=0, le=3)

    # POST /api/summarize: cap rows and cell length sent to the LLM.
    max_summary_input_rows: int = Field(default=80, ge=1, le=500)
    max_summary_cell_chars: int = Field(default=200, ge=16, le=2000)

    # Plain-language summaries: tenant-specific interpretation for dbo.Project.Rag.
    rag_status_meaning: str = Field(
        default=(
            "Rag is tenant-defined; configure RAG_STATUS_MEANING in .env with your "
            "organisation's numeric code meanings (for example, 1=...,2=...,3=...)."
        ),
    )
    # Optional extra lines appended to the summarizer system prompt (org-specific wording).
    governance_summary_hints: str = ""
    # EZPS risk scoring: discrete Likelihood/Impact scales (default 1,3,5); product → 1,3,9,15,25 (max 25).
    risk_likelihood_scale_values: str = "1,3,5"
    risk_impact_scale_values: str = "1,3,5"
    risk_valid_score_values: str = "1,3,9,15,25"
    risk_priority_top_n: int = Field(default=10, ge=1, le=100)
    risk_high_score_threshold: int = Field(default=15, ge=1, le=100)
    risk_open_status_value: int = Field(default=1, ge=0, le=100)
    issue_impact_priority_meaning: str = (
        "Impact: map ints to High/Medium/Low (Red/Amber/Green in UI). "
        "Priority: separate int with same RAG-style meaning in RAID logs."
    )
    default_project_portfolio_scope: str = "inflight"
    governance_live_project_ids: str = ""

    # Task legend / workflow (dbo.ProjectPhaseTask.Status + IsTaskStarted) — confirm per tenant with product.
    # Light blue = not started (Status 2, IsTaskStarted=0). Dark blue = started on time. Green = complete.
    # Amber = delay (Status 3). Red = threat to project (Status 5 when started, or date + ProjectThreshold).
    task_status_not_started: str = "2"
    task_status_delayed_amber: str = "3"
    task_status_threat_red: str = "5"
    # Six phases in order (for NL→SQL hints only): Initiate, Plan, Design, Build, Handover, Close.
    project_phase_names_ordered: str = "Initiate,Plan,Design,Build,Handover,Close"

    # JWT (HS256 via jwt_secret, and/or RS256 via jwt_jwks_url).
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    jwt_organization_claim: str = "organization_id"
    jwt_role_claim: str = "role"
    jwt_required_roles: str = ""
    jwt_jwks_url: str = ""
    jwt_issuer: str = ""
    jwt_audience: str = ""
    jwt_email_claim: str = "email"
    # legacy: body organization_id. jwt: Bearer required; tenant/role from dbo.User.
    auth_mode: str = "legacy"
    # none | file | database (dbo.RolePermission)
    rbac_source: str = "none"

    rbac_table_policy_file: str = ""

    # Dev only: POST /api/auth/dev-token mints a short-lived JWT (never enable in production).
    dev_jwt_endpoint: bool = False

    # Optional governance slice: when non-empty (comma-separated organisation IDs), POST /api/ask
    # (and dev-token minting, when scope is active) is limited to those tenants only.
    ask_allowed_organization_ids: str = ""
    # Lab/eval default tenant when a caller does not pass organization_id (tests, harness).
    # If 0, default_organization_id() uses the first ASK_ALLOWED_ORGANIZATION_IDS value, else 1.
    eval_organization_id: int = 0

    # Optional extra lines appended to the NL→SQL system prompt (e.g. UKPLC PM names, project id ranges).
    governance_test_scope_hint: str = ""
    # Optional UTF-8 text file (path). If set and the file exists, its contents are prepended before
    # governance_test_scope_hint (relative paths resolve from backend/ cwd and from the backend/ package dir).
    governance_test_scope_hint_file: str = ""

    # Audit: append one JSON object per line to this file (None = disabled).
    audit_log_file: Path | None = None
    audit_log_include_sql: bool = False  # if True, include raw SQL in the line (sensitive)

    # Semantic layer / governed BI (Phase: certified plan → compiler; exploratory fallback).
    semantic_layer_enabled: bool = True
    # Directory with entities.yaml, dimensions.yaml, relationships.yaml, rules.yaml, metrics/*.yaml
    semantic_layer_dir: str = "config/semantic"
    # heuristic | llm | auto (auto = LLM only when heuristic does not certify)
    semantic_planner_mode: str = "heuristic"
    # Cap verified examples injected into exploratory prompts (goldens are no longer the rule source).
    max_exploratory_golden_examples: int = Field(default=3, ge=0, le=20)

    def default_organization_id(self) -> int:
        """Tenant for eval/tests when not passed explicitly. Never a product hardcoded UK PLC id."""
        if self.eval_organization_id > 0:
            return self.eval_organization_id
        for part in self.ask_allowed_organization_ids.split(","):
            token = part.strip()
            if token.isdigit():
                return int(token)
        return 1


def get_settings() -> Settings:
    return Settings()
