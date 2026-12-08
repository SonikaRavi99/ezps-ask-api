/*
  Intent: Current 3-month on-time task completion by project manager (DD-approved KPI).
  On-time = completed task ActualFinishDate <= planned EndDate. Companion to golden 44 for trends.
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
)
SELECT
    u.FullName AS project_manager_name,
    SUM(CASE WHEN ct.actual_finish >= @CurStart AND ct.actual_finish < @AsOf
              AND ct.actual_finish <= ct.planned_end THEN 1 ELSE 0 END) AS current_period_on_time_tasks,
    SUM(CASE WHEN ct.actual_finish >= @CurStart AND ct.actual_finish < @AsOf THEN 1 ELSE 0 END)
        AS current_period_total_tasks,
    CAST(
        SUM(CASE WHEN ct.actual_finish >= @CurStart AND ct.actual_finish < @AsOf
                  AND ct.actual_finish <= ct.planned_end THEN 1.0 ELSE 0.0 END)
        / NULLIF(SUM(CASE WHEN ct.actual_finish >= @CurStart AND ct.actual_finish < @AsOf THEN 1 ELSE 0 END), 0)
        AS decimal(10, 4)
    ) AS current_period_on_time_rate,
    SUM(CASE WHEN ct.actual_finish >= @PrevStart AND ct.actual_finish < @CurStart THEN 1 ELSE 0 END)
        AS previous_period_total_tasks,
    CAST(
        SUM(CASE WHEN ct.actual_finish >= @PrevStart AND ct.actual_finish < @CurStart
                  AND ct.actual_finish <= ct.planned_end THEN 1.0 ELSE 0.0 END)
        / NULLIF(SUM(CASE WHEN ct.actual_finish >= @PrevStart AND ct.actual_finish < @CurStart THEN 1 ELSE 0 END), 0)
        AS decimal(10, 4)
    ) AS previous_period_on_time_rate,
    CASE
        WHEN SUM(CASE WHEN ct.actual_finish >= @CurStart AND ct.actual_finish < @AsOf THEN 1 ELSE 0 END) = 0
            THEN N'No current-period completed tasks'
        WHEN SUM(CASE WHEN ct.actual_finish >= @PrevStart AND ct.actual_finish < @CurStart THEN 1 ELSE 0 END) = 0
            THEN N'Current period only — trend not measurable'
        WHEN (
                SUM(CASE WHEN ct.actual_finish >= @CurStart AND ct.actual_finish < @AsOf
                          AND ct.actual_finish <= ct.planned_end THEN 1.0 ELSE 0.0 END)
                / NULLIF(SUM(CASE WHEN ct.actual_finish >= @CurStart AND ct.actual_finish < @AsOf THEN 1 ELSE 0 END), 0)
             ) > (
                SUM(CASE WHEN ct.actual_finish >= @PrevStart AND ct.actual_finish < @CurStart
                          AND ct.actual_finish <= ct.planned_end THEN 1.0 ELSE 0.0 END)
                / NULLIF(SUM(CASE WHEN ct.actual_finish >= @PrevStart AND ct.actual_finish < @CurStart THEN 1 ELSE 0 END), 0)
             )
            THEN N'Improving'
        WHEN (
                SUM(CASE WHEN ct.actual_finish >= @CurStart AND ct.actual_finish < @AsOf
                          AND ct.actual_finish <= ct.planned_end THEN 1.0 ELSE 0.0 END)
                / NULLIF(SUM(CASE WHEN ct.actual_finish >= @CurStart AND ct.actual_finish < @AsOf THEN 1 ELSE 0 END), 0)
             ) < (
                SUM(CASE WHEN ct.actual_finish >= @PrevStart AND ct.actual_finish < @CurStart
                          AND ct.actual_finish <= ct.planned_end THEN 1.0 ELSE 0.0 END)
                / NULLIF(SUM(CASE WHEN ct.actual_finish >= @PrevStart AND ct.actual_finish < @CurStart THEN 1 ELSE 0 END), 0)
             )
            THEN N'Deteriorating'
        ELSE N'Stable'
    END AS calendar_trend_label
FROM CompletedTasks AS ct
INNER JOIN dbo.[User] AS u
    ON u.UserID = ct.ProjectManager
   AND u.IsDeleted = 0
   AND u.OrganisationID = @OrganizationID
GROUP BY u.FullName
HAVING SUM(CASE WHEN ct.actual_finish >= @CurStart AND ct.actual_finish < @AsOf THEN 1 ELSE 0 END) > 0
ORDER BY current_period_on_time_rate DESC, project_manager_name;
