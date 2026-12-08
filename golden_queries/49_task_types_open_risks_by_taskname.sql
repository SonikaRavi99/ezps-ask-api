/*
  Intent: Which task types generate the highest number of risks?
  Prefer TaskName (and PhaseName) — not raw ProjectPhaseTask.TaskType int alone.
  DD: "task 1" is often the first task after each quality gate; risks there may cascade from prior phase/QG delay.
*/
DECLARE @OrganizationID int = 1;

SELECT
    ISNULL(t.TaskName, N'(unnamed task)') AS task_name,
    t.TaskType AS task_type_id,
    ph.PhaseName,
    COUNT(DISTINCT r.RiskID) AS open_risk_count
FROM dbo.RaidRisk AS r
INNER JOIN dbo.Project AS p
    ON p.ProjectID = r.ProjectID
   AND p.IsDeleted = 0
   AND p.OrganizationID = @OrganizationID
   AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
INNER JOIN dbo.ProjectPhaseTask AS t
    ON t.TaskID = r.TaskID
   AND t.IsDeleted = 0
LEFT JOIN dbo.ProjectPhase AS ph
    ON ph.PhaseID = t.PhaseID
   AND ph.IsDeleted = 0
WHERE r.IsDeleted = 0
  AND r.Status = 1
GROUP BY ISNULL(t.TaskName, N'(unnamed task)'), t.TaskType, ph.PhaseName
ORDER BY open_risk_count DESC, task_name;
