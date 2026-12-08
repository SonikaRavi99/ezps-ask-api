/*
  Intent (example): For my organisation, how many active projects are in each RAG band?
  Maps loosely to portfolio health overview.
*/
DECLARE @OrganizationID int = 1;  -- TODO: change for your test tenant

SELECT
    p.Rag,
    COUNT(*) AS project_count
FROM dbo.Project AS p
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
GROUP BY p.Rag
ORDER BY p.Rag;
