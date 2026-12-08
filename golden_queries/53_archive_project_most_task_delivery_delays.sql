/*
  Intent: In the project archive, which closed project had the most task delivery delays?
  Count historically late completed tasks (ActualFinishDate > EndDate) — archive projects.
*/
DECLARE @OrganizationID int = 1;

SELECT
    p.ProjectID,
    p.ProjectName,
    COUNT(*) AS late_completed_task_count
FROM dbo.Project AS p
INNER JOIN dbo.ProjectPhase AS ph
    ON ph.ProjectID = p.ProjectID AND ph.IsDeleted = 0
INNER JOIN dbo.ProjectPhaseTask AS t
    ON t.PhaseID = ph.PhaseID AND t.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND p.IsArchived = 1
  AND t.IsTaskCompleted = 1
  AND COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate)) IS NOT NULL
  AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) IS NOT NULL
  AND COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate))
      > COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate))
GROUP BY p.ProjectID, p.ProjectName
ORDER BY late_completed_task_count DESC, p.ProjectName;
