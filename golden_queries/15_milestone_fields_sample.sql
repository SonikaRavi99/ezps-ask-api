/*
  Intent: Show canonical dbo.ProjectMilestones column names for date/revenue questions.
  MilestoneDate is nvarchar (not datetime); there is no TargetDate column — use the excerpt.
*/
DECLARE @OrganizationID int = 1;

SELECT TOP (50)
    p.ProjectID,
    p.ProjectName,
    m.MilestoneID,
    m.MilestoneName,
    m.MilestoneDate,
    m.RevenueValue,
    m.MilestoneRefNumber
FROM dbo.Project AS p
INNER JOIN dbo.ProjectMilestones AS m
    ON m.ProjectID = p.ProjectID
   AND m.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
ORDER BY p.ProjectName, m.MilestoneID;
