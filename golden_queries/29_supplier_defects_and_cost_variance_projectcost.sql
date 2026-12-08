/*
  Intent: Which suppliers show quality or cost problems on ProjectCost lines?
  QA failure = IsSpecificationMet=0 OR IsDefectFree=0 OR IsQuantityMet=0.
  Over budget (DD): VarianceAgainstBudget is NEGATIVE when over budget; also ActualCost > Budget.
  Join InventorySupplier on SupplierID only — do NOT filter s.OrgnizationID = project tenant.
*/
DECLARE @OrganizationID int = 1;

SELECT
    s.SupplierID,
    s.SupplierName,
    COUNT(*) AS cost_line_count,
    SUM(
        CASE
            WHEN pc.IsSpecificationMet = 0 OR pc.IsDefectFree = 0 OR pc.IsQuantityMet = 0 THEN 1
            ELSE 0
        END
    ) AS qa_failure_line_count,
    SUM(
        CASE
            WHEN ISNULL(pc.VarianceAgainstBudget, 0) < 0
              OR ISNULL(pc.ActualCost, 0) > ISNULL(pc.Budget, 0)
            THEN 1
            ELSE 0
        END
    ) AS over_budget_line_count,
    SUM(
        CASE
            WHEN ISNULL(pc.VarianceAgainstBudget, 0) < 0 THEN ABS(pc.VarianceAgainstBudget)
            WHEN ISNULL(pc.ActualCost, 0) > ISNULL(pc.Budget, 0)
                THEN ISNULL(pc.ActualCost, 0) - ISNULL(pc.Budget, 0)
            ELSE 0
        END
    ) AS total_over_budget_amount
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
ORDER BY qa_failure_line_count DESC,
         over_budget_line_count DESC,
         total_over_budget_amount DESC,
         s.SupplierName;
