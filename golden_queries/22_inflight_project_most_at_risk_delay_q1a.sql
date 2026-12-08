/*
  Intent (Q1a): Which single inflight project is at MOST risk of delay?
  Count only started tasks (IsTaskStarted=1) after StartDate, with EndDate overdue or threat threshold.
  Not-started light-blue tasks (Status=2) must be excluded even if EndDate is in the past.
*/
DECLARE @OrganizationID int = 1;

SELECT TOP 1
    p.ProjectID,
    p.ProjectName,
    p.ProjectThreshold,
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
        THEN t.TaskID END) AS threat_to_project_task_count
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
    OR COUNT(DISTINCT CASE
           WHEN t.IsTaskCompleted = 0 AND t.IsDeleted = 0
                AND t.Status = 5 AND t.IsTaskStarted = 1
           THEN t.TaskID END) > 0
ORDER BY overdue_task_count DESC,
         threat_to_project_task_count DESC,
         p.ProjectName;
