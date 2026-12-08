/*
  Intent: With all archived/closed projects, based on quality delivery performance, which
  suppliers perform best by Project manager? (DD Q2.)
  Same quality measurements as live Q1. ARCHIVE: IsArchived = 1.
  Rank by overall_quality_percent. Join InventorySupplier on SupplierID only.
*/
DECLARE @OrganizationID int = 1;

SELECT
    ISNULL(u.FullName, N'(no project manager)') AS project_manager_name,
    s.SupplierID,
    s.SupplierName,
    COUNT(*) AS total_cost_line_count,
    SUM(
        CASE
            WHEN pc.IsSpecificationMet = 1 AND pc.IsDefectFree = 1 AND pc.IsQuantityMet = 1
            THEN 1 ELSE 0
        END
    ) AS fully_compliant_line_count,
    SUM(
        CASE
            WHEN COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate)) IS NOT NULL
             AND COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate)) IS NOT NULL
             AND COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate))
                 <= COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate))
            THEN 1 ELSE 0
        END
    ) AS on_time_delivery_line_count,
    SUM(
        CASE
            WHEN pc.ActualCost IS NOT NULL AND pc.ActualCost > 0
             AND pc.Budget IS NOT NULL
             AND pc.ActualCost <= pc.Budget
             AND ISNULL(pc.VarianceAgainstBudget, 0) >= 0
            THEN 1 ELSE 0
        END
    ) AS on_budget_line_count,
    CAST(
        SUM(
            CASE WHEN pc.IsSpecificationMet = 1 THEN 1 ELSE 0 END
            + CASE WHEN pc.IsDefectFree = 1 THEN 1 ELSE 0 END
            + CASE WHEN pc.IsQuantityMet = 1 THEN 1 ELSE 0 END
            + CASE
                WHEN COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate)) IS NOT NULL
                 AND COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate)) IS NOT NULL
                 AND COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate))
                     <= COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate))
                THEN 1 ELSE 0
              END
            + CASE
                WHEN pc.ActualCost IS NOT NULL AND pc.ActualCost > 0
                 AND pc.Budget IS NOT NULL
                 AND pc.ActualCost <= pc.Budget
                 AND ISNULL(pc.VarianceAgainstBudget, 0) >= 0
                THEN 1 ELSE 0
              END
        ) * 100.0
        / NULLIF(
            SUM(
                3
                + CASE
                    WHEN COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate)) IS NOT NULL
                     AND COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate)) IS NOT NULL
                    THEN 1 ELSE 0
                  END
                + CASE
                    WHEN pc.ActualCost IS NOT NULL AND pc.ActualCost > 0 AND pc.Budget IS NOT NULL
                    THEN 1 ELSE 0
                  END
            ),
            0
        )
        AS decimal(10, 2)
    ) AS overall_quality_percent
FROM dbo.ProjectCost AS pc
INNER JOIN dbo.Project AS p
    ON p.ProjectID = pc.ProjectID
   AND p.IsDeleted = 0
   AND p.OrganizationID = @OrganizationID
   AND p.IsArchived = 1
INNER JOIN dbo.InventorySupplier AS s
    ON s.SupplierID = pc.SupplierId
   AND s.IsDeleted = 0
LEFT JOIN dbo.[User] AS u
    ON u.UserID = p.ProjectManager
   AND u.IsDeleted = 0
WHERE pc.IsDeleted = 0
  AND pc.SupplierId IS NOT NULL
GROUP BY ISNULL(u.FullName, N'(no project manager)'), s.SupplierID, s.SupplierName
ORDER BY overall_quality_percent DESC,
         fully_compliant_line_count DESC,
         on_time_delivery_line_count DESC,
         on_budget_line_count DESC,
         project_manager_name,
         s.SupplierName;
