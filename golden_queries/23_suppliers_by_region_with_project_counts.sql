/*
  Intent: Suppliers by region (InventorySupplier.City) with how many inflight projects they are linked to.
  Use when asked "suppliers by region" or supplier performance — do NOT require fibre/metre/route filters unless asked.
  Note: tenant column is OrgnizationID (sic). Project link is dbo.Project.SupplierID (often NULL in UKPLC seed data).
*/
DECLARE @OrganizationID int = 1;

SELECT
    COALESCE(NULLIF(LTRIM(RTRIM(s.City)), N''), N'(no city)') AS region,
    s.SupplierID,
    s.SupplierName,
    COUNT(DISTINCT CASE
        WHEN p.ProjectID IS NOT NULL
             AND p.IsDeleted = 0
             AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
        THEN p.ProjectID
    END) AS inflight_project_count
FROM dbo.InventorySupplier AS s
LEFT JOIN dbo.Project AS p
    ON p.SupplierID = s.SupplierID
   AND p.OrganizationID = @OrganizationID
   AND p.IsDeleted = 0
WHERE s.IsDeleted = 0
  AND s.OrgnizationID = @OrganizationID
GROUP BY s.City, s.SupplierID, s.SupplierName
ORDER BY region, inflight_project_count DESC, s.SupplierName;
