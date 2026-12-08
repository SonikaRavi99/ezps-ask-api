/*
  Intent: List all milestone types in the system (lookup labels for ProjectMilestoneTypeId).
  Always join/select dbo.ProjectMilestoneType — never report raw ids 1/3/4 as "type names".
  IMPORTANT: ProjectMilestoneType.OrganisationId is often a SHARED catalog (e.g. 1), not the
  project tenant (e.g. 87). Do NOT filter mt.OrganisationId = request OrganizationID or you get zero rows.
  Prefer: list the catalog, or types used on this tenant's milestones via join on Id only.
*/
DECLARE @OrganizationID int = 1;

SELECT
    mt.Id AS milestone_type_id,
    mt.Name AS milestone_type_name,
    mt.OrganisationId AS type_catalog_organisation_id,
    COUNT(pm.MilestoneID) AS milestones_used_on_tenant
FROM dbo.ProjectMilestoneType AS mt
LEFT JOIN dbo.ProjectMilestones AS pm
    ON pm.ProjectMilestoneTypeId = mt.Id
   AND pm.IsDeleted = 0
LEFT JOIN dbo.Project AS p
    ON p.ProjectID = pm.ProjectID
   AND p.IsDeleted = 0
   AND p.OrganizationID = @OrganizationID
WHERE mt.IsDeleted = 0
GROUP BY mt.Id, mt.Name, mt.OrganisationId
ORDER BY milestones_used_on_tenant DESC, mt.Id;
