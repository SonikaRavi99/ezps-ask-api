/*
  Intent: How many open assumption rows (RaidAssumption) exist per project?
  Maps to governance framework “assumption intelligence” — tune RaidAssumption.Status
  once you map int values (see 11_inspect_raid_status_integers.sql pattern).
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
