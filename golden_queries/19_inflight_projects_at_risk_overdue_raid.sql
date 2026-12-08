/*
  Intent: Which inflight projects are at risk (started overdue tasks, threat-to-project, open issues)?
  Overdue: task started (IsTaskStarted=1), StartDate reached, EndDate before today — not light-blue future tasks.
  Six phases: Initiate → Plan → Design → Build → Handover → Close.
*/
DECLARE @OrganizationID int = 1;

SELECT
    p.ProjectID,
    p.ProjectName,
    COUNT(DISTINCT CASE
        WHEN t.IsTaskCompleted = 0 AND t.IsDeleted = 0
             AND t.IsTaskStarted = 1
             AND t.Status NOT IN (2)
             AND (COALESCE(TRY_CONVERT(date, t.StartDate, 104), TRY_CONVERT(date, t.StartDate)) IS NULL
                  OR COALESCE(TRY_CONVERT(date, t.StartDate, 104), TRY_CONVERT(date, t.StartDate))
                        <= CAST(GETDATE() AS date))
             AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) IS NOT NULL
             AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate))
                   < CAST(GETDATE() AS date)
        THEN t.TaskID END) AS overdue_task_count,
    COUNT(DISTINCT CASE
        WHEN t.IsTaskCompleted = 0 AND t.IsDeleted = 0
             AND (t.Status = 3
                  OR (t.IsTaskStarted = 1 AND t.Status NOT IN (2)
                      AND (COALESCE(TRY_CONVERT(date, t.StartDate, 104), TRY_CONVERT(date, t.StartDate)) IS NULL
                           OR COALESCE(TRY_CONVERT(date, t.StartDate, 104), TRY_CONVERT(date, t.StartDate))
                                 <= CAST(GETDATE() AS date))
                      AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) IS NOT NULL
                      AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate))
                            < CAST(GETDATE() AS date)))
        THEN t.TaskID END) AS delayed_amber_task_count,
    COUNT(DISTINCT CASE
        WHEN t.IsTaskCompleted = 0 AND t.IsDeleted = 0
             AND (t.Status = 5 AND t.IsTaskStarted = 1
                  OR (t.IsTaskStarted = 1 AND t.Status NOT IN (2)
                      AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) IS NOT NULL
                      AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate))
                            < CAST(GETDATE() AS date)
                      AND DATEDIFF(
                            day,
                            COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)),
                            CAST(GETDATE() AS date)
                          ) >= CASE WHEN p.ProjectThreshold > 0 THEN p.ProjectThreshold ELSE 1 END))
        THEN t.TaskID END) AS threat_to_project_task_count,
    (SELECT COUNT(*)
     FROM dbo.RaidIssue AS i
     WHERE i.ProjectID = p.ProjectID AND i.IsDeleted = 0 AND i.Status = 1) AS active_issue_count,
    (SELECT COUNT(*)
     FROM dbo.RaidRisk AS r
     WHERE r.ProjectID = p.ProjectID AND r.IsDeleted = 0 AND r.Status = 1
       AND r.Likelihood IN (1, 3, 5) AND r.Impact IN (1, 3, 5)
       AND (CAST(r.Likelihood AS int) * CAST(r.Impact AS int)) >= 15) AS high_risk_count
FROM dbo.Project AS p
INNER JOIN dbo.ProjectPhase AS ph ON ph.ProjectID = p.ProjectID AND ph.IsDeleted = 0
INNER JOIN dbo.ProjectPhaseTask AS t ON t.PhaseID = ph.PhaseID AND t.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
GROUP BY p.ProjectID, p.ProjectName, p.ProjectThreshold
HAVING COUNT(DISTINCT CASE
           WHEN t.IsTaskCompleted = 0 AND t.IsDeleted = 0
                AND t.IsTaskStarted = 1 AND t.Status NOT IN (2)
                AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) IS NOT NULL
                AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate))
                      < CAST(GETDATE() AS date)
           THEN t.TaskID END) > 0
    OR (SELECT COUNT(*) FROM dbo.RaidIssue AS i
        WHERE i.ProjectID = p.ProjectID AND i.IsDeleted = 0 AND i.Status = 1) > 0
ORDER BY overdue_task_count DESC, threat_to_project_task_count DESC, p.ProjectName;
