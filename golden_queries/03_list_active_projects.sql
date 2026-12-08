/*
  Intent: List active projects for my organisation (sanity check / navigation).
*/
DECLARE @OrganizationID int = 1;  -- change to match your data

SELECT
    p.ProjectID,
    p.ProjectName,
    p.Rag,
    p.ProjectManager,
    p.Approved,
    p.IsArchived
FROM dbo.Project AS p
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
ORDER BY p.ProjectName;
