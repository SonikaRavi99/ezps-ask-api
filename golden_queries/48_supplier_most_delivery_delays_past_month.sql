/*
  Intent: Which supplier has the most delivery delays over the past month? (DD preferred wording;
  change DATEADD for week / 3 months / 6 months.)
  Late = ActualDeliveryDate > PlannedDeliveryDate on dbo.ProjectCost. Include archive.
*/
DECLARE @OrganizationID int = 1;
DECLARE @WindowStart date = DATEADD(month, -1, CAST(GETDATE() AS date));

SELECT
    s.SupplierID,
    s.SupplierName,
    COUNT(*) AS late_delivery_line_count,
    COUNT(DISTINCT pc.ProjectID) AS projects_with_late_delivery_count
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
  AND COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate)) IS NOT NULL
  AND COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate)) IS NOT NULL
  AND COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate))
      > COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate))
  AND COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate))
      >= @WindowStart
GROUP BY s.SupplierID, s.SupplierName
ORDER BY late_delivery_line_count DESC, s.SupplierName;
