/*
  Intent: How many phases does each active project have?
*/
DECLARE @OrganizationID int = 1;

SELECT
    p.ProjectID,
    p.ProjectName,
    COUNT(ph.PhaseID) AS phase_count
FROM dbo.Project AS p
INNER JOIN dbo.ProjectPhase AS ph
    ON ph.ProjectID = p.ProjectID
   AND ph.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
GROUP BY p.ProjectID, p.ProjectName
ORDER BY p.ProjectName;
