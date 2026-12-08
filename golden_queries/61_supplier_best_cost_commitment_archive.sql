/*
  Intent: Best supplier cost commitment — ARCHIVED/closed only (Q2).
  Same rules as live golden 60: ActualCost > 0 required; money totals mandatory.
*/
DECLARE @OrganizationID int = 1;

SELECT
    s.SupplierID,
    s.SupplierName,
    COUNT(*) AS total_cost_lines_with_actuals,
    SUM(
        CASE
            WHEN pc.ActualCost <= pc.Budget
             AND ISNULL(pc.VarianceAgainstBudget, 0) >= 0
            THEN 1 ELSE 0
        END
    ) AS met_cost_commitment_lines,
    CAST(
        SUM(
            CASE
                WHEN pc.ActualCost <= pc.Budget
                 AND ISNULL(pc.VarianceAgainstBudget, 0) >= 0
                THEN 1.0 ELSE 0.0
            END
        ) / NULLIF(COUNT(*), 0)
        AS decimal(10, 4)
    ) AS cost_commitment_rate,
    SUM(pc.Budget) AS total_planned_cost,
    SUM(pc.ActualCost) AS total_actual_cost,
    SUM(pc.ActualCost) - SUM(pc.Budget) AS total_cost_variation
FROM dbo.ProjectCost AS pc
INNER JOIN dbo.Project AS p
    ON p.ProjectID = pc.ProjectID
   AND p.IsDeleted = 0
   AND p.OrganizationID = @OrganizationID
   AND p.IsArchived = 1
INNER JOIN dbo.InventorySupplier AS s
    ON s.SupplierID = pc.SupplierId
   AND s.IsDeleted = 0
WHERE pc.IsDeleted = 0
  AND pc.SupplierId IS NOT NULL
  AND pc.Budget IS NOT NULL
  AND pc.ActualCost IS NOT NULL
  AND pc.ActualCost > 0
GROUP BY s.SupplierID, s.SupplierName
HAVING COUNT(*) > 0
ORDER BY cost_commitment_rate DESC, met_cost_commitment_lines DESC, total_cost_lines_with_actuals DESC, s.SupplierName;
