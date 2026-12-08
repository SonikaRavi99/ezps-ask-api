/*
  Intent: Which project managers have the most unexplained delays (overdue started tasks with no open RAID on the task)?
  Rank by unexplained_delay_tasks_count DESC first; proportion is secondary. Inflight projects only by default.
*/
DECLARE @OrganizationID int = 1;

SELECT
    u.FullName AS project_manager_name,
    SUM(CASE WHEN trs.HasRAID = 0 THEN 1 ELSE 0 END) AS unexplained_delay_tasks_count,
    COUNT(trs.TaskID) AS total_overdue_tasks_count,
    CAST(
        SUM(CASE WHEN trs.HasRAID = 0 THEN 1 ELSE 0 END) * 100.0
        / NULLIF(COUNT(trs.TaskID), 0)
        AS decimal(18, 2)
    ) AS proportion_unexplained_delays_percent
FROM dbo.Project AS p
INNER JOIN dbo.[User] AS u
    ON u.UserID = p.ProjectManager
   AND u.IsDeleted = 0
   AND u.OrganisationID = @OrganizationID
INNER JOIN (
    SELECT
        ot.TaskID,
        ot.ProjectID,
        CASE
            WHEN EXISTS (
                SELECT 1
                FROM dbo.RaidRisk AS rr
                WHERE rr.TaskID = ot.TaskID
                  AND rr.ProjectID = ot.ProjectID
                  AND rr.IsDeleted = 0
                  AND rr.Status = 1
            )
            OR EXISTS (
                SELECT 1
                FROM dbo.RaidIssue AS ri
                WHERE ri.TaskID = ot.TaskID
                  AND ri.ProjectID = ot.ProjectID
                  AND ri.IsDeleted = 0
                  AND ri.Status = 1
            )
            OR EXISTS (
                SELECT 1
                FROM dbo.RaidDependency AS rd
                WHERE rd.TaskID = ot.TaskID
                  AND rd.ProjectID = ot.ProjectID
                  AND rd.IsDeleted = 0
                  AND rd.Status = 1
            )
            THEN 1
            ELSE 0
        END AS HasRAID
    FROM (
        SELECT
            t.TaskID,
            t.ProjectID
        FROM dbo.ProjectPhaseTask AS t
        WHERE t.IsDeleted = 0
          AND t.IsTaskCompleted = 0
          AND t.IsTaskStarted = 1
          AND t.Status NOT IN (2)
          AND (
                COALESCE(TRY_CONVERT(date, t.StartDate, 104), TRY_CONVERT(date, t.StartDate)) IS NULL
                OR COALESCE(TRY_CONVERT(date, t.StartDate, 104), TRY_CONVERT(date, t.StartDate))
                    <= CAST(GETDATE() AS date)
              )
          AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) IS NOT NULL
          AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate))
              < CAST(GETDATE() AS date)
    ) AS ot
) AS trs
    ON trs.ProjectID = p.ProjectID
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
GROUP BY u.FullName
HAVING COUNT(trs.TaskID) > 0
ORDER BY unexplained_delay_tasks_count DESC,
         proportion_unexplained_delays_percent DESC,
         project_manager_name;
