/*
  Intent: Which project phases are most predictable across all projects? (DD)
  Live + archive. Rank COMPLETED-task evidence — never "0 overdue because not started".
  Most predictable = most on-time completed tasks, fewest late completed, fewest RAID on phase tasks.
  RAID = any non-deleted Risk/Issue/Dependency/Assumption on tasks in that phase (not Status=1 only —
  archive RAIDs are often closed). Zero-fill all six phase names.
*/
DECLARE @OrganizationID int = 1;

WITH PhaseNames AS (
    SELECT v.PhaseName, v.PhaseOrder
    FROM (VALUES
        (N'Initiate', 1),
        (N'Plan', 2),
        (N'Design', 3),
        (N'Build', 4),
        (N'Handover', 5),
        (N'Close', 6)
    ) AS v(PhaseName, PhaseOrder)
),
Completed AS (
    SELECT
        ph.PhaseName,
        COUNT(*) AS completed_tasks_in_phase,
        SUM(
            CASE
                WHEN COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate))
                     <= COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate))
                THEN 1 ELSE 0
            END
        ) AS on_time_completed_tasks,
        SUM(
            CASE
                WHEN COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate))
                     > COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate))
                THEN 1 ELSE 0
            END
        ) AS late_completed_tasks
    FROM dbo.Project AS p
    INNER JOIN dbo.ProjectPhase AS ph
        ON ph.ProjectID = p.ProjectID AND ph.IsDeleted = 0
    INNER JOIN dbo.ProjectPhaseTask AS t
        ON t.PhaseID = ph.PhaseID AND t.IsDeleted = 0
    WHERE p.IsDeleted = 0
      AND p.OrganizationID = @OrganizationID
      AND t.IsTaskCompleted = 1
      AND COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate)) IS NOT NULL
      AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) IS NOT NULL
    GROUP BY ph.PhaseName
),
RaidByPhase AS (
    SELECT
        ph.PhaseName,
        COUNT(DISTINCT rr.RiskID) AS risk_count,
        COUNT(DISTINCT ri.IssueID) AS issue_count,
        COUNT(DISTINCT rd.DependencyID) AS dependency_count,
        COUNT(DISTINCT ra.AssumptionID) AS assumption_count
    FROM dbo.Project AS p
    INNER JOIN dbo.ProjectPhase AS ph
        ON ph.ProjectID = p.ProjectID AND ph.IsDeleted = 0
    INNER JOIN dbo.ProjectPhaseTask AS t
        ON t.PhaseID = ph.PhaseID AND t.IsDeleted = 0
    LEFT JOIN dbo.RaidRisk AS rr
        ON rr.TaskID = t.TaskID AND rr.IsDeleted = 0
    LEFT JOIN dbo.RaidIssue AS ri
        ON ri.TaskID = t.TaskID AND ri.IsDeleted = 0
    LEFT JOIN dbo.RaidDependency AS rd
        ON rd.TaskID = t.TaskID AND rd.IsDeleted = 0
    LEFT JOIN dbo.RaidAssumption AS ra
        ON ra.TaskID = t.TaskID AND ra.IsDeleted = 0
    WHERE p.IsDeleted = 0
      AND p.OrganizationID = @OrganizationID
    GROUP BY ph.PhaseName
)
SELECT
    pn.PhaseName,
    ISNULL(c.completed_tasks_in_phase, 0) AS completed_tasks_in_phase,
    ISNULL(c.on_time_completed_tasks, 0) AS on_time_completed_tasks,
    ISNULL(c.late_completed_tasks, 0) AS late_completed_tasks,
    CAST(
        ISNULL(c.on_time_completed_tasks, 0) * 100.0
        / NULLIF(c.completed_tasks_in_phase, 0)
        AS decimal(10, 2)
    ) AS on_time_completion_percent,
    ISNULL(r.risk_count, 0) AS raid_risk_count,
    ISNULL(r.issue_count, 0) AS raid_issue_count,
    ISNULL(r.dependency_count, 0) AS raid_dependency_count,
    ISNULL(r.assumption_count, 0) AS raid_assumption_count,
    (
        ISNULL(r.risk_count, 0) + ISNULL(r.issue_count, 0)
        + ISNULL(r.dependency_count, 0) + ISNULL(r.assumption_count, 0)
    ) AS raid_item_count
FROM PhaseNames AS pn
LEFT JOIN Completed AS c ON c.PhaseName = pn.PhaseName
LEFT JOIN RaidByPhase AS r ON r.PhaseName = pn.PhaseName
ORDER BY
    CASE WHEN c.completed_tasks_in_phase IS NULL OR c.completed_tasks_in_phase = 0 THEN 1 ELSE 0 END,
    on_time_completed_tasks DESC,
    late_completed_tasks ASC,
    raid_item_count ASC,
    pn.PhaseOrder;
