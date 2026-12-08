/*
  Intent: Unresolved issues per inflight project only (live WIP portfolio) — highest first.
  Excludes Projects Archive (IsArchived=1) e.g. Aspley Heath 8k unless user asks archive/all.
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
  AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
GROUP BY p.ProjectID, p.ProjectName
HAVING COUNT(*) > 0
ORDER BY unresolved_issue_count DESC, p.ProjectName;
