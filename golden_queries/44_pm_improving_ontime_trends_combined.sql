/*
  Intent: Which project managers show improving on-time task completion trends?
  Single SELECT (no UNION): current 3-month on-time KPI (DD) PLUS phase-matched comparison —
  active live PhaseName vs same phase on each PM's last 10 archived projects.
  On-time task = IsTaskCompleted=1 AND ActualFinishDate <= EndDate.
  Do not label Improving/Deteriorating unless previous_period_total_tasks > 0.
  Prefer vs_own_history (Above/Below/In line) when calendar prior period is empty.
*/
DECLARE @OrganizationID int = 1;
DECLARE @AsOf date = CAST(GETDATE() AS date);
DECLARE @CurStart date = DATEADD(month, -3, @AsOf);
DECLARE @PrevStart date = DATEADD(month, -6, @AsOf);

WITH CompletedTasks AS (
    SELECT
        p.ProjectManager,
        COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate)) AS actual_finish,
        COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) AS planned_end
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
),
PeriodAgg AS (
    SELECT
        ct.ProjectManager,
        SUM(CASE WHEN ct.actual_finish >= @CurStart AND ct.actual_finish < @AsOf THEN 1 ELSE 0 END) AS cur_total,
        SUM(CASE WHEN ct.actual_finish >= @CurStart AND ct.actual_finish < @AsOf
                  AND ct.actual_finish <= ct.planned_end THEN 1 ELSE 0 END) AS cur_on_time,
        SUM(CASE WHEN ct.actual_finish >= @PrevStart AND ct.actual_finish < @CurStart THEN 1 ELSE 0 END) AS prev_total,
        SUM(CASE WHEN ct.actual_finish >= @PrevStart AND ct.actual_finish < @CurStart
                  AND ct.actual_finish <= ct.planned_end THEN 1 ELSE 0 END) AS prev_on_time
    FROM CompletedTasks AS ct
    GROUP BY ct.ProjectManager
),
LivePmPhase AS (
    SELECT
        p.ProjectManager,
        ph.PhaseName,
        ROW_NUMBER() OVER (
            PARTITION BY p.ProjectManager
            ORDER BY CASE WHEN ph.IsActive = 1 THEN 0 WHEN ph.IsQGActive = 1 THEN 1 ELSE 2 END,
                     ph.PhaseOrder,
                     p.ProjectID
        ) AS rn
    FROM dbo.Project AS p
    INNER JOIN dbo.ProjectPhase AS ph
        ON ph.ProjectID = p.ProjectID AND ph.IsDeleted = 0
    WHERE p.IsDeleted = 0
      AND p.OrganizationID = @OrganizationID
      AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
      AND (ph.IsActive = 1 OR ph.IsQGActive = 1)
),
PmFocusPhase AS (
    SELECT ProjectManager, PhaseName
    FROM LivePmPhase
    WHERE rn = 1
),
ArchivedPmProjects AS (
    SELECT
        p.ProjectID,
        p.ProjectManager,
        ROW_NUMBER() OVER (
            PARTITION BY p.ProjectManager
            ORDER BY COALESCE(p.ArchivedDate, p.UpdatedDate, p.CreatedDate) DESC, p.ProjectID DESC
        ) AS rn
    FROM dbo.Project AS p
    WHERE p.IsDeleted = 0
      AND p.OrganizationID = @OrganizationID
      AND p.IsArchived = 1
),
Last10 AS (
    SELECT ProjectID, ProjectManager FROM ArchivedPmProjects WHERE rn <= 10
),
HistTasks AS (
    SELECT
        l10.ProjectManager,
        f.PhaseName,
        COUNT(*) AS hist_total_tasks,
        SUM(
            CASE
                WHEN COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate))
                     <= COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate))
                THEN 1 ELSE 0
            END
        ) AS hist_on_time_tasks,
        COUNT(DISTINCT l10.ProjectID) AS historical_projects_compared
    FROM Last10 AS l10
    INNER JOIN PmFocusPhase AS f ON f.ProjectManager = l10.ProjectManager
    INNER JOIN dbo.ProjectPhase AS ph
        ON ph.ProjectID = l10.ProjectID AND ph.IsDeleted = 0 AND ph.PhaseName = f.PhaseName
    INNER JOIN dbo.ProjectPhaseTask AS t
        ON t.PhaseID = ph.PhaseID AND t.IsDeleted = 0 AND t.IsTaskCompleted = 1
       AND COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate)) IS NOT NULL
       AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) IS NOT NULL
    GROUP BY l10.ProjectManager, f.PhaseName
),
LivePhaseTasks AS (
    SELECT
        p.ProjectManager,
        f.PhaseName,
        SUM(
            CASE
                WHEN t.IsTaskCompleted = 1
                 AND COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate)) IS NOT NULL
                 AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) IS NOT NULL
                 AND COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate))
                     <= COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate))
                THEN 1 ELSE 0
            END
        ) AS live_on_time_completed,
        SUM(
            CASE
                WHEN t.IsTaskCompleted = 1
                 AND COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate)) IS NOT NULL
                 AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) IS NOT NULL
                THEN 1 ELSE 0
            END
        ) AS live_completed_total
    FROM dbo.Project AS p
    INNER JOIN PmFocusPhase AS f ON f.ProjectManager = p.ProjectManager
    INNER JOIN dbo.ProjectPhase AS ph
        ON ph.ProjectID = p.ProjectID AND ph.IsDeleted = 0 AND ph.PhaseName = f.PhaseName
    INNER JOIN dbo.ProjectPhaseTask AS t
        ON t.PhaseID = ph.PhaseID AND t.IsDeleted = 0
    WHERE p.IsDeleted = 0
      AND p.OrganizationID = @OrganizationID
      AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
    GROUP BY p.ProjectManager, f.PhaseName
)
SELECT
    u.FullName AS project_manager_name,
    ISNULL(pa.cur_on_time, 0) AS current_period_on_time_tasks,
    ISNULL(pa.cur_total, 0) AS current_period_total_tasks,
    CAST(pa.cur_on_time * 1.0 / NULLIF(pa.cur_total, 0) AS decimal(10, 4)) AS current_period_on_time_rate,
    ISNULL(pa.prev_total, 0) AS previous_period_total_tasks,
    CAST(pa.prev_on_time * 1.0 / NULLIF(pa.prev_total, 0) AS decimal(10, 4)) AS previous_period_on_time_rate,
    CASE
        WHEN ISNULL(pa.cur_total, 0) = 0 THEN N'No current-period completed tasks'
        WHEN ISNULL(pa.prev_total, 0) = 0 THEN N'Current period only — trend not measurable'
        WHEN (pa.cur_on_time * 1.0 / pa.cur_total) > (pa.prev_on_time * 1.0 / pa.prev_total) THEN N'Improving'
        WHEN (pa.cur_on_time * 1.0 / pa.cur_total) < (pa.prev_on_time * 1.0 / pa.prev_total) THEN N'Deteriorating'
        ELSE N'Stable'
    END AS calendar_trend_label,
    f.PhaseName AS current_live_phase,
    ISNULL(h.historical_projects_compared, 0) AS historical_projects_compared,
    ISNULL(h.hist_on_time_tasks, 0) AS hist_on_time_tasks,
    ISNULL(h.hist_total_tasks, 0) AS hist_total_tasks,
    CAST(h.hist_on_time_tasks * 1.0 / NULLIF(h.hist_total_tasks, 0) AS decimal(10, 4)) AS hist_phase_on_time_rate,
    CAST(l.live_on_time_completed * 1.0 / NULLIF(l.live_completed_total, 0) AS decimal(10, 4)) AS current_phase_on_time_rate,
    CASE
        WHEN ISNULL(h.hist_total_tasks, 0) = 0 OR ISNULL(l.live_completed_total, 0) = 0 THEN N'Insufficient history'
        WHEN (l.live_on_time_completed * 1.0 / l.live_completed_total)
           > (h.hist_on_time_tasks * 1.0 / h.hist_total_tasks) THEN N'Above history'
        WHEN (l.live_on_time_completed * 1.0 / l.live_completed_total)
           < (h.hist_on_time_tasks * 1.0 / h.hist_total_tasks) THEN N'Below history'
        ELSE N'In line'
    END AS vs_own_phase_history
FROM PmFocusPhase AS f
INNER JOIN dbo.[User] AS u
    ON u.UserID = f.ProjectManager
   AND u.IsDeleted = 0
   AND u.OrganisationID = @OrganizationID
LEFT JOIN PeriodAgg AS pa ON pa.ProjectManager = f.ProjectManager
LEFT JOIN HistTasks AS h ON h.ProjectManager = f.ProjectManager AND h.PhaseName = f.PhaseName
LEFT JOIN LivePhaseTasks AS l ON l.ProjectManager = f.ProjectManager AND l.PhaseName = f.PhaseName
ORDER BY
    CASE
        WHEN ISNULL(pa.prev_total, 0) > 0
         AND (pa.cur_on_time * 1.0 / NULLIF(pa.cur_total, 0)) > (pa.prev_on_time * 1.0 / NULLIF(pa.prev_total, 0))
        THEN 0
        WHEN CASE
                WHEN ISNULL(h.hist_total_tasks, 0) = 0 OR ISNULL(l.live_completed_total, 0) = 0 THEN N'Insufficient history'
                WHEN (l.live_on_time_completed * 1.0 / l.live_completed_total)
                   > (h.hist_on_time_tasks * 1.0 / h.hist_total_tasks) THEN N'Above history'
                ELSE N'other'
             END = N'Above history'
        THEN 1
        ELSE 2
    END,
    current_period_on_time_rate DESC,
    project_manager_name;
