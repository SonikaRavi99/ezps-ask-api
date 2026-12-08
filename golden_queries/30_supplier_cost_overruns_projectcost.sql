/*
  Intent: Which suppliers account for the majority of cost overruns on ProjectCost lines?
  DD: under budget is fine; over budget = negative VarianceAgainstBudget (or ActualCost > Budget).
  Sum overrun amounts as positive magnitudes. Join InventorySupplier on SupplierID only.
*/
DECLARE @OrganizationID int = 1;

SELECT
    s.SupplierID,
    s.SupplierName,
    SUM(
        CASE
            WHEN ISNULL(pc.VarianceAgainstBudget, 0) < 0 THEN ABS(pc.VarianceAgainstBudget)
            WHEN ISNULL(pc.ActualCost, 0) > ISNULL(pc.Budget, 0)
                THEN ISNULL(pc.ActualCost, 0) - ISNULL(pc.Budget, 0)
            ELSE 0
        END
    ) AS total_cost_overrun_amount,
    COUNT(
        DISTINCT CASE
            WHEN ISNULL(pc.VarianceAgainstBudget, 0) < 0
              OR ISNULL(pc.ActualCost, 0) > ISNULL(pc.Budget, 0)
            THEN pc.ProjectID
            ELSE NULL
        END
    ) AS projects_with_overrun_count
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
        WHEN ISNULL(pc.VarianceAgainstBudget, 0) < 0 THEN ABS(pc.VarianceAgainstBudget)
        WHEN ISNULL(pc.ActualCost, 0) > ISNULL(pc.Budget, 0)
            THEN ISNULL(pc.ActualCost, 0) - ISNULL(pc.Budget, 0)
        ELSE 0
    END
) > 0
ORDER BY total_cost_overrun_amount DESC, s.SupplierName;
