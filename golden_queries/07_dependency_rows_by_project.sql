/*
  Intent: How many dependency rows (RaidDependency) exist per project?
*/
DECLARE @OrganizationID int = 1;

SELECT
    p.ProjectID,
    p.ProjectName,
    COUNT(d.DependencyID) AS dependency_row_count
FROM dbo.Project AS p
INNER JOIN dbo.RaidDependency AS d
    ON d.ProjectID = p.ProjectID
   AND d.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
GROUP BY p.ProjectID, p.ProjectName
ORDER BY dependency_row_count DESC, p.ProjectName;
