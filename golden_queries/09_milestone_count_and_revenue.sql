/*
  Intent: Milestones per project and total milestone revenue (if populated).
*/
DECLARE @OrganizationID int = 1;

SELECT
    p.ProjectID,
    p.ProjectName,
    COUNT(m.MilestoneID) AS milestone_count,
    SUM(ISNULL(m.RevenueValue, 0)) AS total_milestone_revenue
FROM dbo.Project AS p
INNER JOIN dbo.ProjectMilestones AS m
    ON m.ProjectID = p.ProjectID
   AND m.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
GROUP BY p.ProjectID, p.ProjectName
ORDER BY p.ProjectName;
