import re
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI

from app.context_loader import load_golden_few_shot, load_schema_snippet
from app.governance_prompt import build_governance_prompt_extension
from app.settings import Settings


def get_chat_model(
    settings: Settings,
    *,
    temperature: float = 0.0,
) -> ChatOpenAI | ChatGoogleGenerativeAI:
    """Shared LLM client for NL→SQL and summarization (same provider as LLM_PROVIDER)."""
    provider = settings.llm_provider.lower().strip()
    if provider == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not set")
        return ChatOpenAI(
            api_key=settings.openai_api_key,
            model=settings.openai_model,
            temperature=temperature,
        )
    if provider == "gemini":
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is not set")
        return ChatGoogleGenerativeAI(
            google_api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            temperature=temperature,
        )
    raise RuntimeError("LLM_PROVIDER must be 'openai' or 'gemini'")


def enrich_db_error_for_repair(exc: BaseException) -> str:
    """
    SQL Server ODBC errors often repeat the same hallucinated column across retries.
    Add explicit repair hints so the next generation does not repeat the mistake.
    """
    s = str(exc)
    if "Invalid column name" in s or "42S22" in s:
        return (
            f"{s}\n\n"
            "The database rejected a column name. Rewrite the SELECT using ONLY column names "
            "that appear in the Schema excerpt for each table. Do not invent generic date columns "
            "(e.g. TargetDate, PlannedEndDate, DueDate) unless that exact identifier is listed for that table. "
            "For milestone date/revenue questions, dbo.ProjectMilestones uses names such as MilestoneDate "
            "(nvarchar), MilestoneName, RevenueValue — verify spelling and table in the excerpt."
        )
    return s


def extract_sql(text: str) -> str:
    fence = re.search(r"```(?:sql|tsql)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence:
        return fence.group(1).strip()
    return text.strip()


def _resolve_governance_hint_file(settings: Settings) -> Path | None:
    raw = settings.governance_test_scope_hint_file.strip()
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


def effective_governance_test_scope_hint(settings: Settings) -> str:
    """Merge optional hint file + GOVERNANCE_TEST_SCOPE_HINT from .env."""
    chunks: list[str] = []
    path = _resolve_governance_hint_file(settings)
    if path is not None:
        try:
            chunks.append(path.read_text(encoding="utf-8").strip())
        except OSError:
            pass
    env_hint = settings.governance_test_scope_hint.strip()
    if env_hint:
        chunks.append(env_hint)
    return "\n\n".join(c for c in chunks if c)


def build_system_prompt(settings: Settings, organization_id: int, question: str) -> str:
    schema = load_schema_snippet(settings, question=question)
    golden = load_golden_few_shot(settings, question=question)
    hint = effective_governance_test_scope_hint(settings)
    scope_hint_block = (
        f"\n\nGovernance test scope (mandatory for this deployment):\n{hint}\n"
        if hint
        else ""
    )
    governance_rules = build_governance_prompt_extension(settings)
    # Exploratory path only: certified metrics are compiled outside the LLM.
    return f"""You are an expert Microsoft SQL Server (T-SQL) analyst for the EZPS application.

This prompt is for the EXPLORATORY path only. Certified EZPS metrics (true profit, supplier late,
QA failure, cost commitment, quality-gate delay, supplier quality by PM, late/unexplained delays)
are defined in the semantic layer and compiled deterministically — do not reinvent those formulas here.

Hard rules:
- Output a single SELECT statement only. No semicolons after it. No comments inside the SQL.
- Read-only: no INSERT/UPDATE/DELETE/DDL.
- Every query that reads project data MUST restrict rows using:
  dbo.Project AS p ... WHERE p.IsDeleted = 0 AND p.OrganizationID = {organization_id}
  (Use that exact OrganizationID value for this request.)
- Prefer aggregates and TOP 100 unless the user clearly needs detail rows.
- If the user asks about a specific named/id entity (project, task, phase, milestone, risk, issue, dependency, assumption),
  avoid "silent zero" results. Keep the main tenant-scoped filters, but shape the query so it can also surface scope checks,
  e.g. matched project/task/phase counts as scalar columns or via a CTE joined into the final SELECT.
  This allows downstream summaries to distinguish "no matching entity under this OrganizationID" from "entity exists but has no matching open rows".
- Never include placeholder comments such as "replace X with actual name". Use the literal from the user question directly.
- Schema discipline: use ONLY identifiers that appear in the schema excerpt below for that table.
  If you are unsure of a column name, prefer joining through dbo.Project and tables listed in the excerpt
  instead of guessing. Names like TargetDate, PlannedEndDate, or DueDate are often WRONG for this database.
- Multi-join protocol (use this for all complex questions; prefer strategy over hardcoded table picks):
  1) Anchor first: start from the entity closest to the user request (project/task/phase/milestone) and enforce tenant scope there.
  2) Expand by relationship evidence: add joins only when there is a clear key path and each join contributes requested evidence.
  3) Join type rule: use INNER JOIN for required evidence ("have blockers", "with open items", "owned by"); use LEFT JOIN only for optional enrichment fields.
  4) Proof columns rule: for each requested concept, return at least one proving column (e.g. id/status/date/owner) so results are auditable.
  5) Ambiguity rule: if multiple plausible join paths exist, prefer the one that preserves tenant filter + IsDeleted filtering + explicit status semantics.
  6) Missing-signal rule: if the requested concept cannot be proven from available columns in schema excerpt, return a diagnostic SELECT that exposes candidate counts instead of guessing.
- Milestones: dbo.ProjectMilestones typically has MilestoneDate (nvarchar), MilestoneName, RevenueValue, ProjectMilestoneTypeId, etc.
  — never invent TargetDate for milestones unless it appears in the excerpt.
- Milestone TYPE questions ("milestone types", "contractual vs regulatory", list types): JOIN dbo.ProjectMilestoneType AS mt
  ON mt.Id = m.ProjectMilestoneTypeId AND mt.IsDeleted = 0.
  Do NOT filter mt.OrganisationId = the request tenant — the type catalog is often shared
  (OrganisationId may differ from Project.OrganizationID = {organization_id}); filtering types
  by tenant returns zero rows.
  SELECT mt.Name AS milestone_type_name (and mt.Id if useful). Never report raw ProjectMilestoneTypeId values
  like 1 or 3 as the answer label. Met/missed uses task ActualFinishDate vs MilestoneDate — not IsCustomerAccepted.
  Open vs missed: do not count later-phase not-started tasks as missed; those milestones are still open.
- Change requests: dbo.CR (CRId, ProjectId, OrganizationId) and dbo.CRDetail. Join to Project and Customer.
  Do not conclude "no change request process" because ChangePlan is empty.
- Pareto (20% / 80%): return contributor, count, and percent_of_total (and cumulative if easy). Do not imply
  an 80/20 split unless the cumulative percent of the top 20% of entities reaches ~80%.
- Profitability variance: restrict to projects with ProjectCost ActualCost > 0 (or ActulBudgetSpend IS NOT NULL).
  Do not SUM planned Revenue−ProjectBudgetExVAT across all live projects as variance.
- Governance / "why" / "root cause" / delay questions: listing dbo.ProjectMilestones alone is NOT sufficient.
  You must pull evidence the app stores: incomplete dbo.ProjectPhaseTask rows linked via MilestoneId,
  and dbo.RaidIssue / dbo.RaidRisk / dbo.RaidDependency (and dbo.RaidAssumption when relevant) tied to the
  same ProjectID and TaskID where those columns exist in the excerpt.
- Portfolio default: unless the user asks for archive/history, restrict dbo.Project with
  (IsArchived = 0 OR IsArchived IS NULL) for inflight/WIP questions.
- Suppliers: master dbo.InventorySupplier; performance facts in dbo.ProjectCost.SupplierId.
  Join InventorySupplier ON SupplierID + IsDeleted only — do NOT filter s.OrgnizationID = project tenant.
  VarianceAgainstBudget OVER budget is NEGATIVE. Supplier late = ActualDeliveryDate > PlannedDeliveryDate.
- There is usually no Region table (use City only as a weak proxy if asked).

Governance rules (from deployment configuration):
{governance_rules}

Schema excerpt (truncated):
{schema}

Optional verified SQL examples (patterns only — NOT the business-rule source of truth):
{golden if golden else "(none selected for this question)"}
{scope_hint_block}"""


def _repair_human_message(
    question: str,
    organization_id: int,
    prior_sql: str,
    failure_reason: str,
) -> str:
    return f"""Your previous T-SQL was rejected by validation or failed on SQL Server. Output ONE corrected SELECT only (no trailing semicolon, no SQL comments).

Same hard rules as before: read-only SELECT, dbo schema, and tenant filter using OrganizationID = {organization_id} (or OrganisationID on User-style tables) where applicable.

Original user question:
{question}

Failed SQL:
{prior_sql}

Problem:
{failure_reason}

Return only the fixed SELECT statement."""


def generate_sql(
    settings: Settings,
    question: str,
    organization_id: int,
    *,
    prior_sql: str | None = None,
    failure_reason: str | None = None,
) -> str:
    if (prior_sql is None) ^ (failure_reason is None):
        raise RuntimeError("prior_sql and failure_reason must both be set or both omitted")

    llm = get_chat_model(settings)

    system = build_system_prompt(settings, organization_id, question)
    if prior_sql is not None and failure_reason is not None:
        human_content = _repair_human_message(
            question, organization_id, prior_sql, failure_reason
        )
    else:
        human_content = (
            f"Organisation / tenant id for this question: {organization_id}\n\n"
            f"User question:\n{question}"
        )
    messages = [
        SystemMessage(content=system),
        HumanMessage(content=human_content),
    ]
    response = llm.invoke(messages)
    return extract_sql(str(response.content))
