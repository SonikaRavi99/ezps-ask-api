/*
  Intent: "Is project X delayed / on track?" — schedule fields on dbo.Project plus workload signals.
  Replace @ProjectName with the project name (e.g. N'FOS1'). Subqueries stay tenant-safe via OrganizationID.
*/
DECLARE @OrganizationID int = 1;
DECLARE @ProjectName nvarchar(40) = N'FOS1';

SELECT
    p.ProjectID,
    p.ProjectName,
    p.Rag,
    p.StartDate,
    p.PlannedCompletionDate,
    p.ExpectedCompletionDate,
    p.PredictedCompletionDate,
    p.PredictedCompletionWeek,
    p.ActualCompletiondDate,
    (
        SELECT COUNT(*)
        FROM dbo.ProjectPhaseTask AS t
        INNER JOIN dbo.ProjectPhase AS ph ON ph.PhaseID = t.PhaseID AND ph.IsDeleted = 0
        INNER JOIN dbo.Project AS px ON px.ProjectID = ph.ProjectID AND px.IsDeleted = 0
        WHERE t.IsDeleted = 0
          AND t.ProjectId = p.ProjectID
          AND px.OrganizationID = @OrganizationID
          AND t.IsTaskCompleted = 0
    ) AS incomplete_tasks,
    (
        SELECT COUNT(*)
        FROM dbo.RaidIssue AS i
        WHERE i.IsDeleted = 0
          AND i.ProjectID = p.ProjectID
    ) AS issue_rows
FROM dbo.Project AS p
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND p.ProjectName = @ProjectName;
