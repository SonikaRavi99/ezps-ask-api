/*
  Intent: Unresolved issues per ARCHIVED project only (Projects Archive / killed or closed WIP).
  Use only when the user explicitly asks about archive, archived projects, or history.
*/
DECLARE @OrganizationID int = 1;

SELECT
    p.ProjectID,
    p.ProjectName,
    COUNT(*) AS unresolved_issue_count
FROM dbo.Project AS p
INNER JOIN dbo.RaidIssue AS i
    ON i.ProjectID = p.ProjectID AND i.IsDeleted = 0 AND i.Status = 1
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND p.IsArchived = 1
GROUP BY p.ProjectID, p.ProjectName
HAVING COUNT(*) > 0
ORDER BY unresolved_issue_count DESC, p.ProjectName;
