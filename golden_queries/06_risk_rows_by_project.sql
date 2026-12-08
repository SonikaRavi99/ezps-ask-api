/*
  Intent: How many risk rows (RaidRisk) exist per project?
*/
DECLARE @OrganizationID int = 1;

SELECT
    p.ProjectID,
    p.ProjectName,
    COUNT(r.RiskID) AS risk_row_count
FROM dbo.Project AS p
INNER JOIN dbo.RaidRisk AS r
    ON r.ProjectID = p.ProjectID
   AND r.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
GROUP BY p.ProjectID, p.ProjectName
ORDER BY risk_row_count DESC, p.ProjectName;
