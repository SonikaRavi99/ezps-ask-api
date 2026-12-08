/*
  Intent: How many tasks are NOT completed per project? (operational backlog shape)
*/
DECLARE @OrganizationID int = 1;

SELECT
    p.ProjectID,
    p.ProjectName,
    COUNT(t.TaskID) AS incomplete_task_count
FROM dbo.Project AS p
INNER JOIN dbo.ProjectPhase AS ph
    ON ph.ProjectID = p.ProjectID
   AND ph.IsDeleted = 0
INNER JOIN dbo.ProjectPhaseTask AS t
    ON t.PhaseID = ph.PhaseID
   AND t.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND t.IsTaskCompleted = 0
GROUP BY p.ProjectID, p.ProjectName
ORDER BY incomplete_task_count DESC, p.ProjectName;
