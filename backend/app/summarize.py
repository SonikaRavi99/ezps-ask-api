"""Plain-language summaries of tabular SQL results (same LLM as NL→SQL)."""

from __future__ import annotations

import json

from langchain_core.messages import HumanMessage, SystemMessage

from app.governance_prompt import risk_scoring_prompt_lines
from app.nl2sql import get_chat_model
from app.settings import Settings

_SUMMARY_RULES = """You explain database query results to a busy EZPS project manager or director.

Conversational reply (mandatory):
- Answer first, in one or two sentences. Lead with the name and number they asked for.
- Do not recap the whole table. Do not list every row unless the question was compare/rank/show-the-data.
- End with exactly one short follow-up offer (e.g. "Would you like the next project manager?" or "Would you like the supporting figures?").
- Do not start with "Exploratory answer" or "not a certified EZPS metric" unless the number is actually unusable (wrong grain, missing spend, type id instead of name).
- If they asked a 80/20 Pareto question and the top slice is not ~80% of the impact, say so plainly (e.g. Father Cruncher is 40% of delayed tasks — that is not an 80/20 split).
- Keep delayed / overdue / strictly overdue / incomplete as separate words matching the columns.

Rules:
- Write 1–2 short sentences in clear, plain English, then the one follow-up question. No SQL jargon unless the user asked for it.
- Use only facts supported by the result rows and column names below. Do not invent numbers or entities.
- If the result set is empty, say clearly that nothing matched.
- For empty results, do NOT conclude "all validated", "no risk", "on track", or similar success outcomes unless
  the returned columns explicitly prove that conclusion. Prefer wording like "no matching records were returned
  for the provided tenant/filters" and note that this can also mean the project/task/phase is absent in that scope.
- Do not invent colour labels (Green/Amber/Red) for dbo.ProjectPhase.PhaseStatus or dbo.Project.Rag unless the
  numeric meanings are stated in RAG_STATUS_MEANING / organisation notes below or in the result set. If the SQL
  filtered on Rag or PhaseStatus with specific integers, do not rename those filters to different colours than
  the question asked for. When row_count is zero, never fabricate which status values were queried; say the
  query returned no rows under its filters.
- If there are many rows, describe the main pattern and mention approximate scale (e.g. "dozens of rows") without listing every row.
- When the question asks for ONE project (e.g. Q1a "most at risk"), name only the top row unless the table explicitly shows a tie; do not list all projects.
- Never invent a "risk score" by adding or multiplying overdue_task_count, issue counts, or RAID counts. EZPS RaidRisk scores are only 1, 3, 9, 15, or 25.
- If columns are overdue_task_count / threat_to_project_task_count, describe those literally — do not relabel them as RAID risk scores.
- EZPS tasks: not-started (light blue) tasks are not overdue. Only started tasks past StartDate and EndDate count as delayed/overdue.
- If a column is total_incomplete_tasks, do not treat that as "overdue tasks" — incomplete includes not-started work. Prefer overdue/threat columns when present.
- Supplier questions: if results are from InventorySupplier only with zero project links, say Project.SupplierID
  may be unset and performance may require dbo.ProjectCost or SupplierPerformanceHistory. If results include
  on_time_delivery_line_count or similar KPI columns, rank using those — do not claim fibre filters caused emptiness.
- Milestone TYPE results: use milestone_type_name (Contractual Payment, Customer Satisfaction, Project Progress,
  Regulatory Approval, Certification, Other). If only ProjectMilestoneTypeId is present, say the name was not
  joined — do NOT call them "Type 1". Default spoken answer: type name and the count only.
- Open vs missed milestones: never call a milestone missed because IsCustomerAccepted is false, or because
  later-phase tasks have not started. Missed = planned date before today AND last linked task finished after
  that date (or incomplete on a phase that has already started). Otherwise it is still open.
- Unexplained delays (project managers): when the result has unexplained_delay_tasks_count,
  late_tasks_with_no_raid, late_tasks_without_raid, or similar count columns (with or without
  proportion_unexplained_delays_percent / percent columns), name the PM with the highest unexplained
  COUNT first — even if the question asks for "proportion" or "highest proportion". A PM with 3
  unexplained late tasks outranks a PM with 1 at 100%. Mention 100% proportion only as secondary context.
- Unexplained delays (definitions): when summarizing late/unexplained delay results, state briefly that
  "late" means started incomplete tasks whose planned EndDate is before today (EZPS amber/overdue rule) —
  not not-started light-blue tasks. This set includes overdue amber tasks; some may also qualify as
  red/threat if past ProjectThreshold, but the query is not red-only unless columns say threat_to_project.
  "Unexplained" means no open risk, issue, or dependency is linked to that task.
- Quality gate delays by phase: if several PhaseName rows share nearly the same high count (e.g. five
  phases all ~244), say this likely means the SQL counted past planned QGFinishDate on archived projects
  (archive headcount), not true late gate closures — do NOT claim every phase equally "causes" delays.
  Prefer wording that flags the metric as unreliable for ranking. For "least", include phases with 0 delays
  when those rows exist; if the table omitted zeros, say so. Default spoken answer: phase name and count.
- Change requests: use dbo.CR joined to Project and Customer. Name the customer and the CR count.
  Do not say EZPS has no change-request data if columns from CR / CRDetail are available.
- Profitability variance: only treat rows with ProjectCost ActualCost (or ActulBudgetSpend) as measurable.
  Do not present SUM of live planned Revenue−Budget as actual variance. If spend is missing, say margin
  cannot be measured yet (pre-Build / no cost lines).
- PM on-time trends: if calendar_trend_label / trend says current-period only (or previous_period rates
  are null/0 with no prior tasks), do NOT lead with "no managers show an improving trend" as the main
  finding — say the MoM trend is not measurable, report current 3-month on-time rates, and if columns
  include current_live_phase / vs_own_phase_history / hist_phase_on_time_rate, lead with who is
  Above / Below their own phase history. Only call Improving/Deteriorating when both periods have data.
- Supplier delivery: if SQL/results used project ActualCompletiondDate/ExpectedCompletionDate, say that is
  project completion — not supplier delivery. True supplier late = ProjectCost ActualDeliveryDate >
  PlannedDeliveryDate. Empty results may mean no ProjectCost lines on live projects; archive often holds history.
- Supplier cost commitment: if columns lack total_planned_cost / total_actual_cost / variation, note that DD
  expects money totals (planned, actual, plus/minus variation), not only a commitment rate.
  Variation: negative = under budget / underspend; positive = overspend — never say "positive variation of -£X".
  If top "100%" suppliers show ~£0 actual vs large planned, say actuals may be missing and ranking is unreliable.
  If the user asked live vs archive but results look identical, say portfolio filter may be missing (IsArchived).
- Supplier defects: QA failures are unchecked IsSpecificationMet / IsDefectFree / IsQuantityMet on ProjectCost.
  Empty MoM increase means no prior+current month with rising QA failure rate under filters — not "no defects exist".
- Suppliers by region: if empty, that is often correct (no Region table; live pre-procurement). Do not invent regions.
- Suppliers best by Project manager (quality): name the highest overall_quality_percent (or fully_compliant rate)
  per PM — not the first row alphabetically. A supplier with 0 compliant of 5 lines is a poor performer, not "best".
  Quality includes spec/defect/quantity AND on-time delivery AND cost variance when those columns exist.
  Empty live is valid (no ProjectCost yet). If live and archive tables look identical, say IsArchived may be missing.
- Profitability: certified actual profit margin is Revenue−ActualCost (column actual_profit_margin_amount).
  Planned profit (Revenue−ProjectBudgetExVAT) is forecast only — say so if that column is present.
  "Consistently profitable" is not an EZPS screen term; if the question used it, do not invent a consistency rule.
- Task-type / risks: if only TaskType int is returned, say the label is unresolved; prefer TaskName. Note that
  "Task 1" often follows each quality gate so risk concentration may be structural.
- Phase predictability: do not call not-started phases (0% complete, 0 overdue) the "most predictable".
  Rank using on_time_completed_tasks (high), late_completed_tasks (low), and RAID counts (low) on live+archive.
  Phases with zero completed tasks have insufficient evidence — mention them last, not as winners.
- Project on-time probability: prefer PredictedCompletionDate vs ExpectedCompletionDate (customer commit);
  do not invent a probability %; may cite PM archive on-time rate if present.
- Why-delayed / missed milestones: never call future or still-open milestones "missed"; separate open vs missed.
  Mutley-style: open milestones awaiting later phases are not missed.
- Missed contractual milestone causes: if results show total_missed_contractual_milestones > 0 but cause is
  "(no task-linked RAID)", say milestones were missed and no open RAID was found on linked tasks — explain
  the chain Milestone → Task → RAID. Do NOT only say "no records" when missed milestones exist.
- Next-milestone miss probability: state this is point-in-time risk on the next OPEN (not-yet-met) milestone.
  If already_missed_milestone_count > 0, mention earlier milestones already missed separately. Do not claim
  the next milestone will definitely be missed. Empty results should not be claimed if open milestones exist.
- Default portfolio is inflight/WIP only — do not mention Projects Archive or archived project names unless
  they appear in the result rows or the user asked about archive. Omit commentary like "also in archive".
- When only inflight projects are returned, describe counts as live inflight projects. Ties are valid (e.g. two projects with 1 issue each).
- Do not repeat the full SQL; you may refer to it only as "the query" if helpful.
"""


def _summary_system_content(settings: Settings) -> str:
    """Single place for governance / schedule interpretation (not per-question branching in code)."""
    parts = [
        _SUMMARY_RULES,
        "\nEZPS governance (apply when the result columns support it):\n",
        f"- dbo.Project.Rag (integer): {settings.rag_status_meaning.strip()}\n",
        "- For questions about delay, on-track status, or schedule: use Rag together with any date "
        "columns returned (e.g. PlannedCompletionDate, ExpectedCompletionDate, PredictedCompletionDate, "
        "ActualCompletiondDate, StartDate). Those fields are often stored as nvarchar — compare "
        "carefully to today's date when inferring delay. If ActualCompletiondDate is non-null, the "
        "project may already be marked complete.\n",
        "- If the query returns incomplete_tasks, open_issues_approx, or similar counts, treat them as "
        "evidence of remaining work or risk.\n",
    ]
    extra = settings.governance_summary_hints.strip()
    if extra:
        parts.append(f"- Organisation notes: {extra}\n")
    parts.append("\nRisk and issue scoring (summaries must match EZPS):\n")
    parts.append("\n".join(risk_scoring_prompt_lines(settings)))
    parts.append("\n")
    return "".join(parts)


def _rows_for_prompt(rows: list[list], *, max_rows: int, max_cell_len: int) -> list[list]:
    out: list[list] = []
    for r in rows[:max_rows]:
        out.append(
            [
                (str(c) if c is None else str(c))[:max_cell_len]
                for c in r
            ]
        )
    return out


def generate_result_summary(
    settings: Settings,
    *,
    question: str,
    sql: str,
    columns: list[str],
    rows: list[list],
    governance_warnings: list[str] | None = None,
) -> str:
    llm = get_chat_model(settings, temperature=0.2)

    sample = _rows_for_prompt(
        rows,
        max_rows=settings.max_summary_input_rows,
        max_cell_len=settings.max_summary_cell_chars,
    )
    table_json = json.dumps(
        {"columns": columns, "rows": sample, "row_count": len(rows)},
        ensure_ascii=False,
    )
    zero_rows_note = ""
    if len(rows) == 0:
        zero_rows_note = (
            "\n\nImportant: row_count is 0. Say only that no rows matched this SQL under its filters. "
            "Do not claim the business entity is absent from the database unless a diagnostic column in "
            "the result explicitly proves a zero count (e.g. CountOfTargetProjects = 0). "
            "Do not invent Green/Amber/Red labels not supported by returned columns.\n"
        )
    warnings_note = ""
    if governance_warnings:
        warnings_note = (
            "\n\nGovernance warnings for this SQL (mention briefly if they affect interpretation):\n"
            + "\n".join(f"- {w}" for w in governance_warnings)
            + "\n"
        )
    human = f"""Original question:
{question}

SQL executed (for your context only; do not recite verbatim):
{sql[:4000]}

Result table (JSON; rows may be truncated for length):
{table_json}
{zero_rows_note}{warnings_note}"""
    messages = [
        SystemMessage(content=_summary_system_content(settings)),
        HumanMessage(content=human),
    ]
    response = llm.invoke(messages)
    text = str(response.content).strip()
    return text
