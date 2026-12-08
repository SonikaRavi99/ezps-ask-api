/*
  Intent: How many assumption rows (RaidAssumption) exist per project?
*/
DECLARE @OrganizationID int = 1;

SELECT
    p.ProjectID,
    p.ProjectName,
    COUNT(a.AssumptionID) AS assumption_row_count
FROM dbo.Project AS p
INNER JOIN dbo.RaidAssumption AS a
    ON a.ProjectID = p.ProjectID
   AND a.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
GROUP BY p.ProjectID, p.ProjectName
ORDER BY assumption_row_count DESC, p.ProjectName;
