/*
  Intent: Projects with project manager display name (joins User).
  Note: dbo.[User].OrganisationID uses UK spelling; Project uses OrganizationID.
*/
DECLARE @OrganizationID int = 1;

SELECT
    p.ProjectID,
    p.ProjectName,
    p.ProjectManager AS project_manager_user_id,
    u.FullName AS project_manager_name
FROM dbo.Project AS p
LEFT JOIN dbo.[User] AS u
    ON u.UserID = p.ProjectManager
   AND u.IsDeleted = 0
   AND u.OrganisationID = @OrganizationID
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
ORDER BY p.ProjectName;
