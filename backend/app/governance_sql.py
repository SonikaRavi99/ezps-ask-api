"""
EZPS governance SQL helpers — business rules driven by Settings, not hardcoded tenants or project IDs.
"""

from __future__ import annotations

from app.settings import Settings


def parse_int_csv(raw: str) -> tuple[int, ...]:
    """Parse comma-separated positive integers from env (e.g. '1,3,5')."""
    out: list[int] = []
    for part in raw.split(","):
        p = part.strip()
        if not p:
            continue
        try:
            v = int(p)
        except ValueError:
            continue
        if v >= 0:
            out.append(v)
    return tuple(out)


def risk_score_expression(
    likelihood_sql: str,
    impact_sql: str,
) -> str:
    """
    EZPS risk evaluation score: product of Likelihood and Impact scale values.

    In EZPS each of Likelihood and Impact uses the discrete scale {1, 3, 5} only;
    the valid products are 1, 3, 9, 15, and 25 (maximum 25). This is the same
    mathematical product but not an arbitrary continuous Impact×Likelihood scale.
    """
    return f"(CAST({likelihood_sql} AS int) * CAST({impact_sql} AS int))"


def risk_score_alias(alias: str = "r") -> str:
    return risk_score_expression(f"{alias}.Likelihood", f"{alias}.Impact")


def risk_scale_where_clause(settings: Settings, alias: str = "r") -> str:
    """Restrict to rows where L/I are on the configured EZPS scale (default 1,3,5)."""
    lik = parse_int_csv(settings.risk_likelihood_scale_values)
    imp = parse_int_csv(settings.risk_impact_scale_values)
    if not lik or not imp:
        return "1=1"
    lik_s = ",".join(str(x) for x in lik)
    imp_s = ",".join(str(x) for x in imp)
    return f"{alias}.Likelihood IN ({lik_s}) AND {alias}.Impact IN ({imp_s})"


def project_portfolio_where_clause(
    settings: Settings,
    alias: str = "p",
    *,
    scope: str | None = None,
) -> str:
    """
    Portfolio scope using dbo.Project.IsArchived (not hardcoded project id lists).

    scope: 'inflight' | 'archive' | 'all' — defaults to settings.default_project_portfolio_scope.
    """
    effective = (scope or settings.default_project_portfolio_scope).strip().lower()
    if effective == "archive":
        return f"{alias}.IsArchived = 1"
    if effective == "all":
        return "1=1"
    # inflight (default): WIP / not archived
    return f"({alias}.IsArchived = 0 OR {alias}.IsArchived IS NULL)"


def optional_live_project_ids_clause(settings: Settings, alias: str = "p") -> str:
    """
    When GOVERNANCE_LIVE_PROJECT_IDS is set in env, add ProjectID IN (...).
    When empty, return 1=1 (no id hardcoding in code paths).
    """
    ids = parse_int_csv(settings.governance_live_project_ids)
    if not ids:
        return "1=1"
    id_s = ",".join(str(x) for x in ids)
    return f"{alias}.ProjectID IN ({id_s})"


def contractual_milestone_predicate(milestone_alias: str = "m") -> str:
    """Contractual payment milestone: positive revenue on ProjectMilestones."""
    return f"{milestone_alias}.RevenueValue > 0"


def task_planned_start_date_expr(task_alias: str = "t") -> str:
    """Parse dbo.ProjectPhaseTask.StartDate (nvarchar) as UK-first date, then fallback."""
    return (
        f"COALESCE(TRY_CONVERT(date, {task_alias}.StartDate, 104), "
        f"TRY_CONVERT(date, {task_alias}.StartDate))"
    )


def task_planned_end_date_expr(task_alias: str = "t") -> str:
    """Parse dbo.ProjectPhaseTask.EndDate (nvarchar) as UK-first date, then fallback."""
    return (
        f"COALESCE(TRY_CONVERT(date, {task_alias}.EndDate, 104), "
        f"TRY_CONVERT(date, {task_alias}.EndDate))"
    )


def task_effective_threat_threshold_days(project_alias: str = "p") -> str:
    """Days past planned end before 'Threat to the project' (ProjectThreshold; default 1 if 0)."""
    return (
        f"CASE WHEN {project_alias}.ProjectThreshold > 0 "
        f"THEN {project_alias}.ProjectThreshold ELSE 1 END"
    )


def _status_in_clause(settings: Settings, field: str, csv_attr: str) -> str | None:
    values = parse_int_csv(getattr(settings, csv_attr))
    if not values:
        return None
    return f"{field} IN ({','.join(str(v) for v in values)})"


def task_has_started_predicate(
    task_alias: str = "t",
    settings: Settings | None = None,
) -> str:
    """
    Task has been started in EZPS workflow (dark blue and beyond).

    Not started (light blue): typically Status=2 and IsTaskStarted=0 — must not count as delayed/overdue.
    Later phases/tasks stay light blue until predecessors complete; parallel tasks can start together.
    """
    not_started = _status_in_clause(settings, f"{task_alias}.Status", "task_status_not_started") if settings else None
    parts = [
        f"{task_alias}.IsDeleted = 0",
        f"{task_alias}.IsTaskCompleted = 0",
        f"{task_alias}.IsTaskStarted = 1",
    ]
    if not_started:
        parts.append(f"{task_alias}.Status NOT IN ({','.join(str(v) for v in parse_int_csv(settings.task_status_not_started))})")
    return " AND ".join(parts)


def task_planned_window_active_predicate(task_alias: str = "t") -> str:
    """Start date has been reached (or missing); task is eligible to be judged delayed."""
    start = task_planned_start_date_expr(task_alias)
    return f"({start} IS NULL OR {start} <= CAST(GETDATE() AS date))"


def task_overdue_predicate(
    task_alias: str = "t",
    project_alias: str | None = None,
    settings: Settings | None = None,
    *,
    include_completed_late: bool = False,
) -> str:
    """
    Started task that is past its planned end date.

    A task cannot be overdue before it is started or before its planned start date (David / EZPS workflow).
    """
    end = task_planned_end_date_expr(task_alias)
    started = task_has_started_predicate(task_alias, settings)
    window = task_planned_window_active_predicate(task_alias)
    past_end = f"{end} IS NOT NULL AND {end} < CAST(GETDATE() AS date)"
    if include_completed_late:
        return (
            f"({started} AND {window} AND {past_end}) OR "
            f"({task_alias}.IsDeleted = 0 AND {task_alias}.IsTaskCompleted = 1 "
            f"AND {task_alias}.ActualFinishDate IS NOT NULL "
            f"AND COALESCE(TRY_CONVERT(date, {task_alias}.ActualFinishDate, 104), "
            f"TRY_CONVERT(date, {task_alias}.ActualFinishDate)) > {end})"
        )
    return f"{started} AND {window} AND {past_end}"


def task_delayed_amber_predicate(
    task_alias: str = "t",
    settings: Settings | None = None,
) -> str:
    """Amber / process delayed: configured Status (default 3) or started task past end (under threat threshold)."""
    overdue = task_overdue_predicate(task_alias, settings=settings)
    if settings:
        amber = _status_in_clause(settings, f"{task_alias}.Status", "task_status_delayed_amber")
        if amber:
            return (
                f"({task_alias}.IsDeleted = 0 AND {task_alias}.IsTaskCompleted = 0 "
                f"AND {amber}) OR ({overdue})"
            )
    return overdue


def task_threat_to_project_predicate(
    task_alias: str = "t",
    project_alias: str = "p",
    settings: Settings | None = None,
) -> str:
    """
    Legend red / 'Threat to the project': started task past end by >= ProjectThreshold days,
    or configured threat Status (default 5) when started.
    """
    end = task_planned_end_date_expr(task_alias)
    thresh = task_effective_threat_threshold_days(project_alias)
    started = task_has_started_predicate(task_alias, settings)
    window = task_planned_window_active_predicate(task_alias)
    by_dates = (
        f"{started} AND {window} AND {end} IS NOT NULL AND {end} < CAST(GETDATE() AS date) "
        f"AND DATEDIFF(day, {end}, CAST(GETDATE() AS date)) >= {thresh}"
    )
    if settings:
        threat = _status_in_clause(settings, f"{task_alias}.Status", "task_status_threat_red")
        if threat:
            return (
                f"({by_dates}) OR "
                f"({task_alias}.IsDeleted = 0 AND {task_alias}.IsTaskCompleted = 0 "
                f"AND {task_alias}.IsTaskStarted = 1 AND {threat})"
            )
    return by_dates


def count_distinct_tasks_case(when_sql: str, task_alias: str = "t") -> str:
    """COUNT(DISTINCT TaskID) for a CASE expression (avoids phase-join double counting)."""
    return f"COUNT(DISTINCT CASE WHEN {when_sql} THEN {task_alias}.TaskID END)"


def project_portfolio_location_expr(project_alias: str = "p") -> str:
    """Inflight vs Projects Archive (IsArchived); incomplete projects may live in either."""
    return (
        f"CASE WHEN {project_alias}.IsArchived = 1 THEN N'Archive' "
        f"ELSE N'Inflight' END"
    )


def open_raid_issue_predicate(issue_alias: str = "i", settings: Settings | None = None) -> str:
    """Unresolved/open issue — default Status = 1 (configure via RISK_OPEN_STATUS_VALUE pattern in settings)."""
    status = settings.risk_open_status_value if settings else 1
    return f"{issue_alias}.IsDeleted = 0 AND {issue_alias}.Status = {status}"
