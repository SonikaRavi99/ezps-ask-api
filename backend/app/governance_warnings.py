"""Heuristic warnings for /api/ask: SQL vs question intent (governance QA)."""

from __future__ import annotations

import re

_RISK_ISSUE_CONVERSION = re.compile(
    r"(risk\s*[-→>]\s*issue|issue\s*[-→>]\s*risk|"
    r"risk.{0,48}\bconversion\b|\bconversion\b.{0,48}risk|"
    r"risks?\s+to\s+issues?|issues?\s+from\s+risks?)",
    re.IGNORECASE | re.DOTALL,
)

_CONTRACTUAL_MILESTONE = re.compile(
    r"contractual.{0,40}milestone|milestone.{0,40}contractual",
    re.IGNORECASE,
)

_MILESTONE_TYPE = re.compile(
    r"milestone\s+types?|types?\s+of\s+milestones?",
    re.IGNORECASE,
)

_MILESTONE_SUCCESS = re.compile(
    r"milestone\s+success|successful\s+milestones?|business\s+units?",
    re.IGNORECASE,
)

_SUPPLIER_COST_OR_DELIVERY = re.compile(
    r"supplier.{0,48}(cost|overrun|delivery|defect|rework|variance|perform|commitment)|"
    r"(cost\s+overrun|delivery\s+delay|defect\s+rate|cost\s+commitment).{0,48}supplier|"
    r"increasing\s+delivery\s+delay",
    re.IGNORECASE | re.DOTALL,
)

_SUPPLIER_QUALITY_BY_PM = re.compile(
    r"supplier.{0,80}(project\s*manager|quality\s+delivery)|"
    r"(project\s*manager|quality\s+delivery).{0,80}supplier|"
    r"perform\s+best\s+by\s+project\s*manager",
    re.IGNORECASE | re.DOTALL,
)

_SUPPLIER_DEFECT_RATE = re.compile(
    r"supplier.{0,48}defect|defect\s+rate.{0,48}supplier|increasing\s+defect",
    re.IGNORECASE | re.DOTALL,
)

_SUPPLIER_DELIVERY_TREND = re.compile(
    r"increasing\s+delivery\s+delay|delivery\s+delay.{0,40}over\s+time|"
    r"most\s+delivery\s+delay",
    re.IGNORECASE | re.DOTALL,
)

_PROFITABILITY_TREND = re.compile(
    r"increasingly\s+profit|becoming\s+(?:more\s+)?profit|less\s+profit|"
    r"profitab\w*.{0,40}(?:trend|increas|decreas|customer|variance)|"
    r"consistently\s+deliver\s+profit|profitable\s+projects|"
    r"profitability\s+variance",
    re.IGNORECASE | re.DOTALL,
)

_CHANGE_REQUEST = re.compile(
    r"change\s+request|\bcrs?\b|project\s+change",
    re.IGNORECASE,
)

_CONTRACTUAL_LIKELY_MISSED = re.compile(
    r"contractual.{0,40}milestone.{0,40}(likely|at\s+risk|most\s+likely)|"
    r"(likely|at\s+risk).{0,40}contractual.{0,40}milestone|"
    r"probability.{0,40}missing.{0,40}next\s+milestone|"
    r"missing\s+their\s+next\s+milestone",
    re.IGNORECASE | re.DOTALL,
)

_UNEXPLAINED_DELAYS = re.compile(
    r"unexplained\s+delay|late\s+tasks?\s+(?:with\s+no\s+raid|without\s+raid)|"
    r"proportion.{0,40}unexplained|no\s+raid.{0,40}late\s+tasks?",
    re.IGNORECASE,
)

_UNEXPLAINED_COUNT_COL = re.compile(
    r"unexplained_delay_tasks_count|late_tasks_with_no_raid|late_tasks_without_raid",
    re.IGNORECASE,
)


def _order_by_proportion_before_count(sql_lower: str) -> bool:
    """True when ORDER BY sorts by proportion before an unexplained-delay count column."""
    m = re.search(r"\border\s+by\b(.+?)(?:\boffset\b|\bfetch\b|$|;)", sql_lower, re.DOTALL)
    if not m:
        return False
    order = m.group(1)
    prop = re.search(r"proportion", order)
    if not prop:
        return False
    count = _UNEXPLAINED_COUNT_COL.search(order)
    if not count:
        return True
    return prop.start() < count.start()

_MILESTONE_ROOT_CAUSE = re.compile(
    r"root\s+cause.{0,40}milestone|milestone.{0,40}(missed|root\s+cause)|"
    r"why.{0,40}milestone.{0,40}miss|"
    r"common\s+causes?\s+of\s+missed|causes?\s+of\s+missed\s+contractual",
    re.IGNORECASE | re.DOTALL,
)

_QUALITY_GATE_DELAY = re.compile(
    r"quality\s+gate\s+delay|qg\s+delay|phases?\s+generate.{0,40}quality\s+gate|"
    r"quality\s+gate.{0,40}(?:delay|late)|least\s+number\s+of\s+quality\s+gate",
    re.IGNORECASE | re.DOTALL,
)

_ARCHIVE_SCOPE = re.compile(
    r"\b(?:archiv|closed\s+projects?|historical)\b",
    re.IGNORECASE,
)

_PM_ONTIME_TREND = re.compile(
    r"(improving|deteriorat\w*|trend).{0,60}on[-\s]?time|"
    r"on[-\s]?time.{0,60}(improving|deteriorat\w*|trend)|"
    r"on[-\s]?time\s+task\s+completion",
    re.IGNORECASE | re.DOTALL,
)

_TASK_TYPE_RISKS = re.compile(
    r"task\s+types?.{0,40}risk|risks?.{0,40}task\s+types?",
    re.IGNORECASE | re.DOTALL,
)

_PHASE_PREDICTABLE = re.compile(
    r"phase.{0,40}predictable|predictable.{0,40}phase",
    re.IGNORECASE | re.DOTALL,
)

_PROJECT_TYPE_DELAYS = re.compile(
    r"project\s+types?.{0,40}(delivery\s+)?delay|(delivery\s+)?delay.{0,40}project\s+types?",
    re.IGNORECASE | re.DOTALL,
)

_ON_TIME_PROBABILITY = re.compile(
    r"probability.{0,40}(complete|complet\w+|on\s*time)|"
    r"(complete|complet\w+)\s+on\s*time.{0,40}probability",
    re.IGNORECASE | re.DOTALL,
)

_PM_MILESTONE_ACHIEVE = re.compile(
    r"(probability|achieve).{0,40}milestone|milestone.{0,40}(probability|achieve)|"
    r"project\s+manager.{0,40}milestone",
    re.IGNORECASE | re.DOTALL,
)

_DELIVERY_RELIABILITY = re.compile(
    r"delivery\s+reliability|consistently\s+deliver",
    re.IGNORECASE,
)


def _archive_qg_uses_past_planned_only(sql_lower: str) -> bool:
    """True when archive QG-delay SQL filters planned QGFinishDate < today without actual-close compare."""
    if "qgfinishdate" not in sql_lower:
        return False
    has_actual = "actualfinishdate" in sql_lower
    # Past-planned pattern: QGFinishDate compared to GETDATE()/today without requiring actual > planned.
    past_planned = bool(
        re.search(
            r"qgfinishdate[\s\S]{0,120}(?:getdate|current_timestamp|cast\s*\(\s*getdate)",
            sql_lower,
        )
        or re.search(
            r"(?:getdate|current_timestamp)[\s\S]{0,80}qgfinishdate",
            sql_lower,
        )
    )
    if not past_planned:
        return False
    # If SQL also has actual_qg_close > planned style, allow it.
    if has_actual and re.search(
        r"actual(?:finishdate|_qg_close)[\s\S]{0,80}>\s*[\s\S]{0,40}(?:qgfinishdate|planned)",
        sql_lower,
    ):
        return False
    if has_actual and re.search(
        r"(?:qgfinishdate|planned)[\s\S]{0,80}<\s*[\s\S]{0,40}actual",
        sql_lower,
    ):
        return False
    return True


def warnings_for_ask(question: str, sql: str) -> list[str]:
    """
    Return short, non-secret strings for the API client when SQL may not match the question.

    These are hints only; they do not replace human review of sql + rows.
    """
    out: list[str] = []
    q = question.strip()
    s = sql.lower().replace("[", "").replace("]", "")

    if _RISK_ISSUE_CONVERSION.search(q) and "raidissue" not in s:
        out.append(
            "Governance: the question looks like risk→issue conversion, but the SQL does not reference "
            "dbo.RaidIssue. Any conversion rate in a summary is not grounded in issue rows. "
            "Ensure RaidIssue appears in the schema slice (SCHEMA_SLICE_ALWAYS_TABLES) and increase "
            "MAX_LLM_SCHEMA_CHARS if the excerpt is truncated."
        )

    if _CONTRACTUAL_MILESTONE.search(q) and "projectmilestones" in s and "revenuevalue" not in s:
        out.append(
            "Governance: you asked about contractual milestones; this SQL touches ProjectMilestones but "
            "does not reference RevenueValue. Align with your rule (often contractual = RevenueValue > 0) "
            "for both list and SUM queries."
        )

    if _CONTRACTUAL_LIKELY_MISSED.search(q) and "revenuevalue" in s:
        if "overdue" not in s and "threat" not in s and "likelihood_to_be_missed" not in s:
            out.append(
                "Governance: 'likely to be missed' is predictive — prefer ranking open/future contractual "
                "milestones by linked overdue/threat tasks and open RAID, not only counting already-missed "
                "past milestones. Separate 'already missed' from 'at risk of being missed'."
            )

    if re.search(r"next\s+milestone|missing\s+their\s+next\s+milestone", q, re.IGNORECASE):
        if "projectmilestones" not in s:
            out.append(
                "Governance: next-milestone miss probability needs dbo.ProjectMilestones; "
                "next = soonest not-yet-met milestone (task ActualFinishDate), exclude already-met."
            )
        elif "inner join" in s and ("overdue" in s or "enddate" in s) and "left join" not in s:
            out.append(
                "Governance: do not INNER JOIN only overdue tasks and return empty — LEFT JOIN risk "
                "signals; always return the next open milestone when one exists; include "
                "already_missed_milestone_count separately."
            )

    if _SUPPLIER_DEFECT_RATE.search(q):
        if "projectcost" not in s:
            out.append(
                "Governance: supplier defect-rate questions should use dbo.ProjectCost QA flags "
                "(IsSpecificationMet, IsDefectFree, IsQuantityMet) — not dbo.ProjectDefect alone "
                "(often empty; column Spelling SuppierID). Include archive if live has no cost lines."
            )
        elif "increasing" in q.lower() and "lag(" not in s:
            out.append(
                "Governance: 'increasing defect rates' needs MoM QA failure rates with LAG(...) "
                "and prior month IS NOT NULL — do not use LAG(..., 0) which invents increases from first month."
            )

    if _SUPPLIER_DELIVERY_TREND.search(q):
        if "planneddeliverydate" not in s or "actualdeliverydate" not in s:
            out.append(
                "Governance: supplier delivery delays use dbo.ProjectCost PlannedDeliveryDate vs "
                "ActualDeliveryDate (late by 1+ day) — not Project.ActualCompletiondDate / "
                "ExpectedCompletionDate. Include archive; for 'increasing' use MoM LAG with prior IS NOT NULL."
            )
        elif "increasing" in q.lower() and "lag(" not in s and "dateadd" not in s:
            out.append(
                "Governance: 'increasing delivery delays' should MoM-count late ProjectCost lines with "
                "LAG and prior month IS NOT NULL, or use an explicit past week/month/3/6-month window."
            )

    if _PROFITABILITY_TREND.search(q):
        if "actulbudgetspend" not in s and "projectcost" not in s:
            out.append(
                "Governance: profitable-customer / increasingly-profitable questions need measurable spend "
                "(ProjectCost.ActualCost and/or ActulBudgetSpend). Planned Revenue−ProjectBudgetExVAT is "
                "planned profit only (DD) — not true margin. Prefer archive if live has no cost lines."
            )
        elif re.search(r"consistently\s+deliver\s+profit|profitable\s+projects", q, re.IGNORECASE):
            if "projectcost" not in s:
                out.append(
                    "Governance: 'consistently deliver profitable projects' must use dbo.ProjectCost "
                    "ActualCost (true profit = RevenueExVAT − SUM(ActualCost)) and profit percent — "
                    "not ProjectBudgetExVAT alone."
                )
        elif "actulbudgetspend" in s and "is not null" not in s.replace("isnull", ""):
            # soft: many queries use ISNULL(spend,0) which invents zero margin
            if "isnull(p.actulbudgetspend" in s or "isnull(actulbudgetspend" in s:
                out.append(
                    "Governance: do not ISNULL(ActulBudgetSpend, 0) for profitability conclusions — "
                    "NULL means cannot measure yet (pre-Build / no PO), not zero spend or 'not unprofitable'."
                )

    if _MILESTONE_TYPE.search(q):
        has_type_lookup = bool(re.search(r"\b(?:from|join)\s+dbo\.projectmilestonetype\b", s))
        if not has_type_lookup:
            out.append(
                "Governance: milestone TYPE questions should join dbo.ProjectMilestoneType "
                "(ProjectMilestoneTypeId → Name), not MilestoneName or raw type id alone. "
                "Join on mt.Id only — do not filter mt.OrganisationId to the project tenant "
                "(type catalog is often shared under OrganisationId=1)."
            )
        elif re.search(
            r"projectmilestonetype\b[\s\S]{0,200}organisationid\s*=\s*\d+",
            s,
        ) or re.search(
            r"organisationid\s*=\s*\d+[\s\S]{0,80}projectmilestonetype",
            s,
        ):
            out.append(
                "Governance: dbo.ProjectMilestoneType is a shared catalog — do not require "
                "mt.OrganisationId = the project OrganizationID (that often returns zero rows). "
                "Join mt.Id = ProjectMilestoneTypeId only; keep tenant filter on dbo.Project."
            )
        if "iscustomeraccepted" in s and "missed" in q.lower():
            out.append(
                "Governance: missed milestones should use task ActualFinishDate vs MilestoneDate — "
                "not IsCustomerAccepted alone."
            )

    if _MILESTONE_SUCCESS.search(q) and "iscustomeraccepted" in s:
        out.append(
            "Governance: milestone success should be met vs missed from task completion evidence — "
            "not customer-acceptance rate."
        )

    if _SUPPLIER_COST_OR_DELIVERY.search(q):
        if "projectcost" not in s and ("supplierid" in s or "inventorysupplier" in s or "actualcompletion" in s):
            out.append(
                "Governance: supplier delivery/cost/defect questions should use dbo.ProjectCost "
                "(PlannedDeliveryDate, ActualDeliveryDate, Budget, ActualCost, QA flags) — "
                "not dbo.Project.SupplierID or project completion dates alone."
            )
        if "inventorysupplier" in s and re.search(
            r"inventorysupplier\b[\s\S]{0,220}orgnizationid\s*=\s*\d+",
            s,
        ):
            out.append(
                "Governance: dbo.InventorySupplier is often a shared catalog — do not require "
                "s.OrgnizationID = the project OrganizationID (that drops most supplier cost rows). "
                "Join on SupplierID only; keep tenant filter on dbo.Project."
            )
        if "varianceagainstbudget" in s and re.search(
            r"varianceagainstbudget\s*>\s*0",
            s,
        ):
            out.append(
                "Governance: VarianceAgainstBudget OVER budget is NEGATIVE (DD). Use "
                "VarianceAgainstBudget < 0 or ActualCost > Budget for overruns — not variance > 0."
            )
        if re.search(r"cost\s+commitment|best\s+cost", q, re.IGNORECASE):
            if "budget" not in s or "actualcost" not in s:
                out.append(
                    "Governance: cost-commitment answers must include SUM(Budget) planned total, "
                    "SUM(ActualCost), and variation (Actual−Budget, plus or minus) — not only a rate."
                )
            if not re.search(r"actualcost\s*>\s*0", s):
                out.append(
                    "Governance: only score ProjectCost lines where ActualCost IS NOT NULL AND "
                    "ActualCost > 0 (Budget present). £0 actual with Budget>0 is not met commitment."
                )
            live_q = bool(re.search(r"\b(live|inflight|active)\b", q, re.IGNORECASE))
            archive_q = bool(re.search(r"\b(archiv|closed)\b", q, re.IGNORECASE))
            if live_q and not archive_q and "isarchived" not in s:
                out.append(
                    "Governance: live/active cost-commitment must filter "
                    "(p.IsArchived = 0 OR p.IsArchived IS NULL) — otherwise live and archive return the same rows."
                )
            if archive_q and not live_q and "isarchived = 1" not in s:
                out.append(
                    "Governance: archived/closed cost-commitment must filter p.IsArchived = 1 — "
                    "otherwise live and archive return the same rows."
                )

    if _SUPPLIER_QUALITY_BY_PM.search(q):
        if "projectcost" not in s:
            out.append(
                "Governance: suppliers best by Project manager (quality delivery) must use "
                "dbo.ProjectCost QA/delivery/cost columns — not dbo.Project.SupplierID alone."
            )
        else:
            if "isspecificationmet" not in s or "planneddeliverydate" not in s:
                out.append(
                    "Governance: quality delivery by PM needs IsSpecificationMet/IsDefectFree/"
                    "IsQuantityMet AND on-time (ActualDeliveryDate vs PlannedDeliveryDate) AND "
                    "on-budget (VarianceAgainstBudget >= 0 / ActualCost <= Budget) — not "
                    "fully_compliant counts alone."
                )
            if "projectmanager" not in s and "fullname" not in s:
                out.append(
                    "Governance: group by Project.ProjectManager joined to dbo.[User].FullName."
                )
            live_q = bool(re.search(r"\b(live|inflight|active)\b", q, re.IGNORECASE))
            archive_q = bool(re.search(r"\b(archiv|closed)\b", q, re.IGNORECASE))
            if live_q and not archive_q and "isarchived" not in s:
                out.append(
                    "Governance: live quality-by-PM must filter "
                    "(p.IsArchived = 0 OR p.IsArchived IS NULL) — otherwise live and archive "
                    "return the same supplier rows (DD: live is often pre-procurement / empty)."
                )
            if archive_q and not live_q and "isarchived = 1" not in s:
                out.append(
                    "Governance: archived quality-by-PM must filter p.IsArchived = 1 — "
                    "otherwise live and archive return the same rows."
                )

    if _UNEXPLAINED_DELAYS.search(q):
        if not _UNEXPLAINED_COUNT_COL.search(s):
            out.append(
                "Governance: unexplained-delay questions need a count column such as "
                "unexplained_delay_tasks_count or late_tasks_with_no_raid — not proportion alone."
            )
        elif _order_by_proportion_before_count(s):
            out.append(
                "Governance: ORDER BY unexplained_delay_tasks_count (or late_tasks_with_no_raid) DESC "
                "before proportion_unexplained_delays_percent. Proportion-first ranking mis-ranks PMs "
                "(e.g. 100% on 1 task beats 75% on 3 unexplained tasks)."
            )

    if _MILESTONE_ROOT_CAUSE.search(q):
        if "isarchived" not in s and "archive" not in q.lower():
            out.append(
                "Governance: milestone missed / root-cause questions default to inflight projects "
                "(IsArchived = 0 OR IsArchived IS NULL) unless the user asks for archive/history."
            )
        if "contractual" in q.lower() or "common cause" in q.lower():
            if "revenuevalue" not in s:
                out.append(
                    "Governance: contractual missed-milestone causes require RevenueValue > 0."
                )
            if "milestoneid" not in s.replace(" ", "") and "projectmilestones" in s:
                # weak - better check RAID join path
                pass
            # Prefer LEFT JOIN pattern via tasks; warn if SQL only selects from RAID without ProjectMilestones count path
            if "projectmilestones" not in s and ("raidrisk" in s or "raidissue" in s):
                out.append(
                    "Governance: causes of missed contractual milestones must start from "
                    "ProjectMilestones (RevenueValue>0, missed by task evidence), then LEFT JOIN "
                    "tasks and RAID — Milestone → Task → RAID. Do not return empty RAID-only results."
                )
            if "left join" not in s and ("inner join" in s and ("raidrisk" in s or "raidissue" in s)):
                out.append(
                    "Governance: use LEFT JOIN from missed contractual milestones to task RAID "
                    "so missed milestones with no open RAID still appear (DD-approved diagnostic)."
                )

    if _QUALITY_GATE_DELAY.search(q):
        archive_q = bool(_ARCHIVE_SCOPE.search(q))
        archive_sql = "isarchived = 1" in s or (
            "isarchived" in s and "archiv" in q.lower()
        )
        if archive_q or archive_sql:
            if _archive_qg_uses_past_planned_only(s) or (
                "qgfinishdate" in s and "actualfinishdate" not in s
            ):
                out.append(
                    "Governance: for CLOSED/archived quality gate delays, compare actual close "
                    "(Quality Gate/QG task ActualFinishDate, else MAX completed-task ActualFinishDate) "
                    "AFTER planned QGFinishDate. Do not use QGFinishDate < GETDATE() alone — that "
                    "counts nearly every archived phase (~archive project headcount per PhaseName)."
                )
        if re.search(r"\bleast\b|\bfewest\b", q, re.IGNORECASE):
            # Encourage zero-fill; warn if SQL only returns delayed phases without LEFT JOIN pattern.
            if "left join" not in s and "values" not in s and "phaseorder" not in s:
                out.append(
                    "Governance: 'least' quality gate delays should zero-fill all six phase names "
                    "(Initiate–Close) so phases with 0 delays appear; do not return only phases that "
                    "had delays and call that row 'least'."
                )

    if _PM_ONTIME_TREND.search(q):
        has_phase_match = (
            "current_live_phase" in s
            or "vs_own_phase_history" in s
            or "hist_phase_on_time" in s
            or ("isarchived = 1" in s and "phasename" in s and "actualfinishdate" in s)
        )
        if not has_phase_match:
            out.append(
                "Governance: on-time trend questions should include phase-matched history — "
                "active live PhaseName vs the same phase on each PM's last 10 archived projects "
                "(vs_own_phase_history), not only calendar MoM when the prior period is empty. "
                "Also keep current 3-month on_time / total task counts in the same SELECT."
            )

    if _TASK_TYPE_RISKS.search(q):
        if "taskname" not in s and "task_name" not in s:
            out.append(
                "Governance: task-type risk questions should group by TaskName (and PhaseName), "
                "not raw TaskType int alone. Note first-after-QG 'Task 1' structural confound."
            )

    if _PHASE_PREDICTABLE.search(q):
        if "actualfinishdate" not in s or "istaskcompleted" not in s:
            out.append(
                "Governance: phase predictability should use on-time vs late COMPLETED tasks "
                "(ActualFinishDate vs EndDate) across live+archive — not zero-overdue on not-started phases."
            )
        if "raidrisk" not in s and "raidissue" not in s:
            out.append(
                "Governance: phase predictability must include RAID counts on phase tasks "
                "(Risk/Issue/Dependency/Assumption) — DD ranks fewest RAIDs as well as on-time vs late."
            )
        if "isarchived = 0" in s and "isarchived = 1" not in s and "union" not in s:
            out.append(
                "Governance: phase predictability should include archived projects as well as live — "
                "later phases (Build/Close) only complete in archive."
            )

    if _PROJECT_TYPE_DELAYS.search(q) and "projecttypeid" in s and "projectname" not in s:
        out.append(
            "Governance: prefer ProjectID/ProjectName for which project has the most task delivery "
            "delays (live and/or archive) — ProjectTypeID alone is not what DD wants."
        )

    if _ON_TIME_PROBABILITY.search(q):
        if "predictedcompletiondate" not in s or "expectedcompletiondate" not in s:
            out.append(
                "Governance: on-time probability should compare PredictedCompletionDate to "
                "ExpectedCompletionDate (customer commit), and may include PM archive on-time rate. "
                "Do not invent a probability percentage without those evidence columns."
            )

    if _PM_MILESTONE_ACHIEVE.search(q) and "iscustomeraccepted" in s:
        out.append(
            "Governance: PM milestone achievement uses met/missed from task ActualFinishDate — "
            "not IsCustomerAccepted / unaccepted counts."
        )

    if _DELIVERY_RELIABILITY.search(q):
        if "actualcompletionddate" not in s:
            out.append(
                "Governance: delivery reliability should use completed projects "
                "(ActualCompletiondDate vs ExpectedCompletionDate) across live completed + archive."
            )

    if _CHANGE_REQUEST.search(q):
        if not re.search(r"\b(?:from|join)\s+(?:dbo\.)?cr\b", s):
            out.append(
                "Governance: project change requests are dbo.CR / dbo.CRDetail "
                "(join ProjectId → Project → Customer). Do not use ChangePlan or conclude "
                "there is no CR module."
            )

    if re.search(r"\bmissed\s+milestone|milestones?\s+missed", q, re.IGNORECASE):
        if "iscustomeraccepted" in s and "actualfinishdate" not in s:
            out.append(
                "Governance: missed vs open milestones use last linked task ActualFinishDate "
                "versus MilestoneDate — not IsCustomerAccepted. Later-phase not-started tasks "
                "mean the milestone is still open, not missed."
            )

    return out


def governance_repair_reason(warnings: list[str]) -> str | None:
    """When SQL ran but governance warnings fired, ask the model to fix before returning."""
    if not warnings:
        return None
    return (
        "The SQL executed but failed governance checks. Return ONE corrected SELECT only:\n"
        + "\n".join(f"- {w}" for w in warnings)
    )
