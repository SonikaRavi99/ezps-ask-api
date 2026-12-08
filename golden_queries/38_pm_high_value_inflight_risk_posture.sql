/*
  Intent: For high-value projects, show inflight risk posture by project manager.
  Do NOT call this a "success rate". Keep it separate from archived on-time performance (query 37).
  High-value default: RevenueExVAT > 0.
*/
DECLARE @OrganizationID int = 1;

WITH InflightHighValueProjects AS (
    SELECT
        p.ProjectID,
        p.ProjectManager
    FROM dbo.Project AS p
    WHERE p.IsDeleted = 0
      AND p.OrganizationID = @OrganizationID
      AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
      AND p.RevenueExVAT > 0
),
TaskRisk AS (
    SELECT
        ihv.ProjectID,
        COUNT(DISTINCT CASE
            WHEN t.IsDeleted = 0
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
            THEN t.TaskID
        END) AS overdue_started_task_count,
        COUNT(DISTINCT CASE
            WHEN t.IsDeleted = 0
             AND t.IsTaskCompleted = 0
             AND t.IsTaskStarted = 1
             AND (
                    t.Status = 5
                    OR (
                        t.Status NOT IN (2)
                        AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) IS NOT NULL
                        AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate))
                            < CAST(GETDATE() AS date)
                    )
                 )
            THEN t.TaskID
        END) AS threat_task_count
    FROM InflightHighValueProjects AS ihv
    LEFT JOIN dbo.ProjectPhaseTask AS t
        ON t.ProjectId = ihv.ProjectID
    GROUP BY ihv.ProjectID
),
RaidRisk AS (
    SELECT
        ihv.ProjectID,
        SUM(CASE WHEN ri.IsDeleted = 0 AND ri.Status = 1 THEN 1 ELSE 0 END) AS open_issue_count,
        SUM(CASE WHEN rr.IsDeleted = 0 AND rr.Status = 1 THEN 1 ELSE 0 END) AS open_risk_count
    FROM InflightHighValueProjects AS ihv
    LEFT JOIN dbo.RaidIssue AS ri
        ON ri.ProjectID = ihv.ProjectID
    LEFT JOIN dbo.RaidRisk AS rr
        ON rr.ProjectID = ihv.ProjectID
    GROUP BY ihv.ProjectID
)
SELECT
    u.FullName AS project_manager_name,
    COUNT(*) AS inflight_high_value_projects,
    SUM(ISNULL(tr.overdue_started_task_count, 0)) AS overdue_started_task_count,
    SUM(ISNULL(tr.threat_task_count, 0)) AS threat_task_count,
    SUM(ISNULL(rr.open_issue_count, 0)) AS open_issue_count,
    SUM(ISNULL(rr.open_risk_count, 0)) AS open_risk_count
FROM InflightHighValueProjects AS ihv
INNER JOIN dbo.[User] AS u
    ON u.UserID = ihv.ProjectManager
   AND u.IsDeleted = 0
LEFT JOIN TaskRisk AS tr
    ON tr.ProjectID = ihv.ProjectID
LEFT JOIN RaidRisk AS rr
    ON rr.ProjectID = ihv.ProjectID
GROUP BY u.FullName
ORDER BY threat_task_count DESC,
         overdue_started_task_count DESC,
         open_issue_count DESC,
         open_risk_count DESC,
         u.FullName;
