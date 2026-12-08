/*
  Intent: Which suppliers have the most delivery delays (ProjectCost lines where ActualDeliveryDate > PlannedDeliveryDate)?
  Use dbo.ProjectCost + InventorySupplier — NOT Project.ActualCompletiondDate / Project.SupplierID alone.
  IMPORTANT: InventorySupplier.OrgnizationID is often a SHARED catalog (e.g. 1) while projects are OrganizationID=87.
  Join suppliers on SupplierID + IsDeleted only — do NOT require s.OrgnizationID = project tenant.
  Tenant scope stays on dbo.Project.OrganizationID. Cost data is often on archived projects.
*/
DECLARE @OrganizationID int = 1;

SELECT
    s.SupplierID,
    s.SupplierName,
    COUNT(*) AS cost_line_count,
    SUM(
        CASE
            WHEN COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate)) IS NOT NULL
             AND COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate)) IS NOT NULL
             AND COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate))
                 > COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate))
            THEN 1
            ELSE 0
        END
    ) AS late_delivery_line_count
FROM dbo.ProjectCost AS pc
INNER JOIN dbo.Project AS p
    ON p.ProjectID = pc.ProjectID
   AND p.IsDeleted = 0
   AND p.OrganizationID = @OrganizationID
INNER JOIN dbo.InventorySupplier AS s
    ON s.SupplierID = pc.SupplierId
   AND s.IsDeleted = 0
WHERE pc.IsDeleted = 0
  AND pc.SupplierId IS NOT NULL
GROUP BY s.SupplierID, s.SupplierName
HAVING SUM(
    CASE
        WHEN COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate)) IS NOT NULL
         AND COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate)) IS NOT NULL
         AND COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate))
             > COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate))
        THEN 1
        ELSE 0
    END
) > 0
ORDER BY late_delivery_line_count DESC, s.SupplierName;
