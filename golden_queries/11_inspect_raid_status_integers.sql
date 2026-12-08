/*
  Intent: Discover which int values Status uses (run once; not tenant-filtered on RAID alone).
  After you see results, you can add WHERE Status IN (...) to "open" queries.
*/
DECLARE @OrganizationID int = 1;

SELECT 'RaidIssue' AS src, i.Status, COUNT(*) AS cnt
FROM dbo.RaidIssue AS i
INNER JOIN dbo.Project AS p ON p.ProjectID = i.ProjectID AND p.IsDeleted = 0
WHERE i.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
GROUP BY i.Status

UNION ALL

SELECT 'RaidRisk', r.Status, COUNT(*)
FROM dbo.RaidRisk AS r
INNER JOIN dbo.Project AS p ON p.ProjectID = r.ProjectID AND p.IsDeleted = 0
WHERE r.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
GROUP BY r.Status

UNION ALL

SELECT 'RaidDependency', d.Status, COUNT(*)
FROM dbo.RaidDependency AS d
INNER JOIN dbo.Project AS p ON p.ProjectID = d.ProjectID AND p.IsDeleted = 0
WHERE d.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
GROUP BY d.Status

ORDER BY src, Status;
