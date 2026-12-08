/*
  Intent: Which suppliers consistently meet delivery commitments? (archive-first when live has no cost lines)
  On-time ProjectCost line: ActualDeliveryDate <= PlannedDeliveryDate; also QA all met; variance not over budget
  (over budget = VarianceAgainstBudget < 0).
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
                 <= COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate))
            THEN 1 ELSE 0
        END
    ) AS on_time_delivery_line_count,
    SUM(
        CASE
            WHEN pc.IsSpecificationMet = 1 AND pc.IsDefectFree = 1 AND pc.IsQuantityMet = 1 THEN 1
            ELSE 0
        END
    ) AS qa_all_met_line_count,
    SUM(
        CASE
            WHEN ISNULL(pc.VarianceAgainstBudget, 0) >= 0
             AND ISNULL(pc.ActualCost, 0) <= ISNULL(pc.Budget, 0)
            THEN 1 ELSE 0
        END
    ) AS within_budget_line_count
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
HAVING COUNT(*) > 0
ORDER BY on_time_delivery_line_count DESC, qa_all_met_line_count DESC, within_budget_line_count DESC, s.SupplierName;
