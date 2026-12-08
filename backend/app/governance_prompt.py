"""Build governance instruction blocks for NL→SQL and summarization from Settings."""

from __future__ import annotations

from app.governance_sql import (
    open_raid_issue_predicate,
    parse_int_csv,
    project_portfolio_where_clause,
    risk_score_alias,
    risk_scale_where_clause,
    task_delayed_amber_predicate,
    task_has_started_predicate,
    task_overdue_predicate,
    task_planned_end_date_expr,
    task_planned_start_date_expr,
    task_planned_window_active_predicate,
    task_threat_to_project_predicate,
)
from app.settings import Settings


def risk_scoring_prompt_lines(settings: Settings) -> list[str]:
    lik = ",".join(str(x) for x in parse_int_csv(settings.risk_likelihood_scale_values))
    imp = ",".join(str(x) for x in parse_int_csv(settings.risk_impact_scale_values))
    valid = ",".join(str(x) for x in parse_int_csv(settings.risk_valid_score_values))
    expr = risk_score_alias("r")
    lines = [
        "EZPS Risk scoring (mandatory — not a generic continuous Impact×Likelihood model):",
        f"- Likelihood and Impact each use only the discrete scale values: {lik}.",
        f"- RiskScore = {expr} (product of those two scale values).",
        f"- Valid RiskScore results are only: {valid}. Maximum score is 25, not 9.",
        f"- Never describe score 9 as the 'highest possible' score; rank with ORDER BY RiskScore DESC.",
        f"- Open risks: dbo.RaidRisk.Status = {settings.risk_open_status_value}.",
        f"- Optional high-severity tag: RiskScore >= {settings.risk_high_score_threshold} "
        "(15 or 25 on the 1/3/5 scale) — still list lower open scores when the question asks for all critical/high risks.",
        f"- When filtering risks, prefer: {risk_scale_where_clause(settings, 'r')}.",
    ]
    if settings.issue_impact_priority_meaning.strip():
        lines.append(
            f"- Issues (dbo.RaidIssue): Impact and Priority are separate int indicators. "
            f"{settings.issue_impact_priority_meaning.strip()}"
        )
    return lines


def portfolio_scope_prompt_lines(settings: Settings) -> list[str]:
    inflight = project_portfolio_where_clause(settings, scope="inflight")
    archive = project_portfolio_where_clause(settings, scope="archive")
    lines = [
        "Project portfolio scope (use dbo.Project.IsArchived — do not guess project ids unless user names them):",
        f"- Default for 'inflight', 'live', 'WIP', 'work in progress': AND {inflight}.",
        f"- When user asks 'archive', 'archived', 'closed portfolio': AND {archive}.",
        "- DEFAULT for governance questions (issues, risks, overdue, counts per project): inflight/WIP only — "
        f"AND {inflight}. Omit Projects Archive (IsArchived=1) unless the user says archive, archived, "
        "history, or all portfolios. Archive = completed/killed projects no longer in progress.",
        "- When user asks archive only: AND (p.IsArchived = 1). When user asks both, UNION or two labelled result sets.",
        "- Optional column portfolio_location only when user explicitly compares inflight vs archive in one result.",
    ]
    if settings.governance_live_project_ids.strip():
        lines.append(
            "- Optional env GOVERNANCE_LIVE_PROJECT_IDS is set: for live inflight questions "
            "you may also filter ProjectID IN that list in addition to IsArchived=0."
        )
    else:
        lines.append(
            "- Do not filter to a fixed ProjectID list unless the user names a project or id."
        )
    return lines


def conversational_reply_prompt_lines() -> list[str]:
    return [
        "Conversational reply (David / EZPS agent — the SQL may still return full evidence):",
        "- The user-facing answer is short: name + number first. Tables are evidence, not the default reply.",
        "- Pareto 80/20: if the top 20% of entities do not account for ~80% of the measure, say the 80/20 split is not met.",
        "- Do not treat delayed, overdue, strictly overdue, and incomplete as the same column.",
    ]


def change_request_prompt_lines() -> list[str]:
    return [
        "Change requests (not ChangePlan email drafts):",
        "- Project change requests live in dbo.CR (CRId, CRNumber, ProjectId, OrganizationId) and dbo.CRDetail.",
        "- Join CR.ProjectId → dbo.Project.ProjectID (tenant on Project.OrganizationID). Customer via Project.CustomerID.",
        "- Live vs archive: filter Project.IsArchived. Count CRs per customer; do not say EZPS has no CR module.",
        "- ChangePlan is a different table (email/plan drafts) — do not use it as the CR log.",
    ]


def dates_and_milestones_prompt_lines() -> list[str]:
    return [
        "Dates (UK / EZPS storage):",
        "- Many date columns are nvarchar (e.g. MilestoneDate, PlannedCompletionDate, ExpectedCompletionDate).",
        "- Interpret user-facing dates as UK order (day/month/year), e.g. 01.05.2023 = 1 May 2023, not US January 5.",
        "- For 'missed' or 'past due' milestones: compare parsed milestone date to today; do not swap month/day.",
        "- Customer / contractual delivery date is often dbo.Project.ExpectedCompletionDate (verify in schema excerpt).",
        "- Contractual milestone: dbo.ProjectMilestones.RevenueValue > 0 and usually linked via ProjectPhaseTask.MilestoneId.",
        "- Open vs missed: a milestone is OPEN (not missed) when linked tasks are still in later phases that have not started.",
        "  Missed only when MilestoneDate < today AND (last linked task ActualFinishDate > MilestoneDate",
        "  OR a linked task is incomplete on a phase that has already started). Never use IsCustomerAccepted as missed.",
        "- Milestone TYPE: join ProjectMilestoneType.Name (Contractual Payment, Customer Satisfaction, Project Progress,",
        "  Regulatory Approval, Certification, Other). Never answer with raw type id or MilestoneName as the type.",
    ]


def workflow_and_task_legend_prompt_lines(settings: Settings) -> list[str]:
    phases = settings.project_phase_names_ordered.strip() or (
        "Initiate,Plan,Design,Build,Handover,Close"
    )
    not_started = settings.task_status_not_started.strip() or "2"
    amber = settings.task_status_delayed_amber.strip() or "3"
    red = settings.task_status_threat_red.strip() or "5"
    started = task_has_started_predicate("t", settings)
    window = task_planned_window_active_predicate("t")
    start = task_planned_start_date_expr("t")
    end = task_planned_end_date_expr("t")
    overdue = task_overdue_predicate("t", settings=settings)
    threat = task_threat_to_project_predicate("t", "p", settings)
    return [
        "EZPS workflow (six phases per project — mandatory for delay/overdue/pending task questions):",
        f"- Phase order: {phases}. Each phase has tasks; tasks may have open RaidIssue/RaidRisk/RaidDependency (not every task).",
        "- Until the previous phase/task is finished, later tasks often stay not-started (light blue) — do not count them as delayed.",
        "- Two or three tasks may run in parallel (all can be dark blue / amber / red / green while active).",
        "Task legend (dbo.ProjectPhaseTask.Status + IsTaskStarted + StartDate/EndDate):",
        f"- Light blue / not started: Status IN ({not_started}) and IsTaskStarted = 0 — never overdue or delayed.",
        "- Dark blue: started (IsTaskStarted = 1) and on time (before planned end).",
        "- Green: completed (IsTaskCompleted = 1).",
        f"- Amber / process delayed: Status IN ({amber}) or started task past EndDate.",
        f"- Red / threat to project: Status IN ({red}) with IsTaskStarted = 1, or started task past EndDate by ProjectThreshold days.",
        f"- Started (eligible for delay): {started}.",
        f"- Planned start reached: {window} using StartDate: {start}.",
        f"- Overdue / pending delay count: {overdue}.",
        f"- Threat to project count: {threat}.",
        "- Never treat every incomplete task as overdue; exclude not-started and tasks whose StartDate is still in the future.",
    ]


def delay_and_threat_prompt_lines(settings: Settings) -> list[str]:
    return [
        *workflow_and_task_legend_prompt_lines(settings),
        "Q1 / Q1a answers:",
        "- Q1: list inflight projects with overdue_task_count, delayed_amber_task_count, threat_to_project_task_count.",
        "- Q1a: SELECT TOP 1 ORDER BY overdue_task_count DESC, threat_to_project_task_count DESC — not RaidRisk score.",
        "- Count tasks with COUNT(DISTINCT t.TaskID). Do not use dbo.Project.Rag alone for task legend red.",
    ]


def phase_and_rag_prompt_lines(settings: Settings) -> list[str]:
    return [
        "Phases and activity:",
        "- Only one phase should be actively in progress; later phases stay not-started until the quality gate closes.",
        "- Phase RAG: dbo.ProjectPhase.PhaseStatus (int), quality gate dates QGStartDate/QGFinishDate — apply the same "
        "'cannot be delayed before started / before start date' rule when judging phase delay.",
        "- Quality gate DELAY counts by PhaseName:",
        "  * Inflight: planned QGFinishDate < today and gate still open (IsQGActive/IsActive or no completed QG task).",
        "  * Archive/closed: actual close after planned QGFinishDate (Quality Gate/QG task ActualFinishDate, else "
        "MAX completed-task ActualFinishDate in the phase). Do NOT use QGFinishDate < GETDATE() alone on archive "
        "(that yields ~identical counts per phase ≈ archived project headcount).",
        "  * 'Least' delays: zero-fill all six phase names; ORDER BY count ASC.",
        "- Project-level Rag: dbo.Project.Rag (int) — separate from task legend colours.",
    ]


def supplier_and_customer_prompt_lines() -> list[str]:
    return [
        "Suppliers and customers (discover tables from schema excerpt — do not hardcode city or supplier names):",
        "- Search the schema for tables/columns containing Supplier (e.g. InventorySupplier, ProjectCost.SupplierId, "
        "SupplierPerformanceHistory, SupplierTaskRateCard, ProjectDefectSupplier, WorkOrderDetail, ProjectSite).",
        "- Master supplier: dbo.InventorySupplier — tenant column OrgnizationID (spelling in DB), SupplierName, City, Postcode.",
        "- Delivery / performance facts often live in dbo.ProjectCost (SupplierId, planned/actual dates, "
        "IsSpecificationMet, IsDefectFree, IsQuantityMet) joined to dbo.Project for OrganizationID.",
        "- dbo.Project.SupplierID is optional; it is often NULL while ProjectCost.SupplierId is populated — "
        "do not use only Project.SupplierID INNER JOIN for performance questions.",
        "- Region: use InventorySupplier.City (or Customer.City for customer-centric questions). "
        "There is usually no dbo.Region table — only use columns that appear in the schema excerpt.",
        "- 'Perform best by region': there is usually no Region table (DD). City is only a proxy. "
        "Empty live is correct when there are no ProjectCost lines. Do not remap region → project manager "
        "unless the user asks by Project manager.",
        "- Suppliers best by Project manager (quality delivery): GROUP BY PM (Project.ProjectManager → User) "
        "and InventorySupplier; rank by overall quality % from QA flags + on-time + on-budget. "
        "Live vs archive must filter IsArchived. Return proof counts, not an unranked dump.",
        "- dbo.SupplierPerformanceHistory holds period snapshots (JsonText); ProjectCost is usually better for SQL aggregates.",
        "- Do NOT invent fibre, route, metre, or multisite filters unless the user asks.",
        "- If a path returns rows but KPI cannot be computed, explain which tables were used and what is missing.",
    ]


def raid_join_prompt_lines(settings: Settings) -> list[str]:
    open_issue = open_raid_issue_predicate("i", settings)
    return [
        "RAID joins:",
        "- Risk→Issue: no direct FK; do not fabricate conversion rates. Use RaidIssue for issue questions; diagnostic counts if linking is impossible.",
        "- Count risks and issues separately in GROUP BY phase queries — do not add risk_count + issue_count as if one metric unless user asks for total RAID items.",
        "Unresolved / open issues (dbo.RaidIssue):",
        f"- Open issue predicate: {open_issue}.",
        "- 'How many unresolved issues per project' (default): inflight projects only; "
        f"AND {project_portfolio_where_clause(settings, 'p', scope='inflight')}; "
        "ORDER BY unresolved_issue_count DESC. Do not include Aspley Heath-style archive rows unless asked.",
        "- Open issues on archived projects are out of scope for default WIP reporting — user must ask for archive explicitly.",
    ]


def build_governance_prompt_extension(settings: Settings) -> str:
    """Merged lines for system prompts (hint file is prepended separately in nl2sql)."""
    chunks = [
        *conversational_reply_prompt_lines(),
        *risk_scoring_prompt_lines(settings),
        *portfolio_scope_prompt_lines(settings),
        *dates_and_milestones_prompt_lines(),
        *change_request_prompt_lines(),
        *delay_and_threat_prompt_lines(settings),
        *phase_and_rag_prompt_lines(settings),
        *supplier_and_customer_prompt_lines(),
        *raid_join_prompt_lines(settings),
    ]
    return "\n".join(chunks)
