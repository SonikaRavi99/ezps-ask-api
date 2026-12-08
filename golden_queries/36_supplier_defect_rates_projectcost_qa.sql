/*
  Intent: Which suppliers show increasing (or highest) defect rates over time?
  Use dbo.ProjectCost QA flags — NOT dbo.ProjectDefect. Defect line =
  IsSpecificationMet=0 OR IsDefectFree=0 OR IsQuantityMet=0.
  Join InventorySupplier on SupplierID only (shared catalog). Prefer archive when live has no cost lines.
  For true MoM increase: LAG without default 0; require previous month IS NOT NULL.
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
    CAST(
        SUM(
            CASE
                WHEN pc.IsSpecificationMet = 0 OR pc.IsDefectFree = 0 OR pc.IsQuantityMet = 0 THEN 1.0
                ELSE 0
            END
        ) * 100.0 / NULLIF(COUNT(*), 0)
        AS decimal(10, 2)
    ) AS qa_failure_rate_percent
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
        WHEN pc.IsSpecificationMet = 0 OR pc.IsDefectFree = 0 OR pc.IsQuantityMet = 0 THEN 1
        ELSE 0
    END
) > 0
ORDER BY qa_failure_rate_percent DESC, qa_failure_line_count DESC, s.SupplierName;
