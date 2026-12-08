/*
  Intent: Which suppliers perform best by region (supplier City)?
  Use dbo.ProjectCost (SupplierId) + dbo.InventorySupplier — NOT only dbo.Project.SupplierID (often NULL).
  KPI examples: on-time delivery (ActualDeliveryDate <= PlannedDeliveryDate), compliance flags
  (IsSpecificationMet, IsDefectFree, IsQuantityMet). Region = InventorySupplier.City unless schema shows otherwise.
*/
DECLARE @OrganizationID int = 1;

SELECT
    COALESCE(NULLIF(LTRIM(RTRIM(s.City)), N''), N'(no city)') AS region,
    s.SupplierID,
    s.SupplierName,
    COUNT(*) AS cost_line_count,
    SUM(CASE
        WHEN pc.IsSpecificationMet = 1 AND pc.IsDefectFree = 1 AND pc.IsQuantityMet = 1 THEN 1
        ELSE 0
    END) AS fully_compliant_line_count,
    SUM(CASE
        WHEN COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate)) IS NOT NULL
         AND COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate)) IS NOT NULL
         AND COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate))
             <= COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate))
        THEN 1
        ELSE 0
    END) AS on_time_delivery_line_count
FROM dbo.ProjectCost AS pc
INNER JOIN dbo.Project AS p
    ON p.ProjectID = pc.ProjectID
   AND p.IsDeleted = 0
   AND p.OrganizationID = @OrganizationID
INNER JOIN dbo.InventorySupplier AS s
    ON s.SupplierID = pc.SupplierId
   AND s.IsDeleted = 0
  -- do not filter s.OrgnizationID = tenant (supplier catalog often shared under org 1)
WHERE pc.IsDeleted = 0
  AND pc.SupplierId IS NOT NULL
GROUP BY s.City, s.SupplierID, s.SupplierName
ORDER BY on_time_delivery_line_count DESC,
         fully_compliant_line_count DESC,
         cost_line_count DESC,
         s.SupplierName;
