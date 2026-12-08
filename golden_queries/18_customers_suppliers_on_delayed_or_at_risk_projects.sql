/*
  Intent: Which customers or suppliers are most frequently associated with delayed or at-risk projects?
  Uses evidence-based project qualification:
  - delayed schedule (predicted/planned slip, or planned date in past while not actually completed), OR
  - open high risk (Status=1 and Likelihood*Impact >= 15).
*/
DECLARE @OrganizationID int = 1;

SELECT TOP (100)
    x.EntityType,
    x.EntityName,
    x.EntityID,
    x.ProjectCount
FROM (
    SELECT
        N'Customer' AS EntityType,
        c.CustomerName AS EntityName,
        CAST(c.CustomerID AS bigint) AS EntityID,
        COUNT(DISTINCT p.ProjectID) AS ProjectCount
    FROM dbo.Project AS p
    INNER JOIN dbo.Customer AS c
        ON c.CustomerID = p.CustomerID
       AND c.IsDeleted = 0
    WHERE p.IsDeleted = 0
      AND p.OrganizationID = @OrganizationID
      AND (
            (
              COALESCE(TRY_CONVERT(date, p.PredictedCompletionDate, 104), TRY_CONVERT(date, p.PredictedCompletionDate)) IS NOT NULL
              AND COALESCE(TRY_CONVERT(date, p.PlannedCompletionDate, 104), TRY_CONVERT(date, p.PlannedCompletionDate)) IS NOT NULL
              AND COALESCE(TRY_CONVERT(date, p.PredictedCompletionDate, 104), TRY_CONVERT(date, p.PredictedCompletionDate))
                    > COALESCE(TRY_CONVERT(date, p.PlannedCompletionDate, 104), TRY_CONVERT(date, p.PlannedCompletionDate))
            )
            OR
            (
              p.ActualCompletiondDate IS NULL
              AND COALESCE(TRY_CONVERT(date, p.PlannedCompletionDate, 104), TRY_CONVERT(date, p.PlannedCompletionDate)) IS NOT NULL
              AND COALESCE(TRY_CONVERT(date, p.PlannedCompletionDate, 104), TRY_CONVERT(date, p.PlannedCompletionDate)) < CAST(GETDATE() AS date)
            )
            OR EXISTS (
              SELECT 1
              FROM dbo.RaidRisk AS rr
              WHERE rr.ProjectID = p.ProjectID
                AND rr.IsDeleted = 0
                AND rr.Status = 1
                AND rr.Likelihood IS NOT NULL
                AND rr.Impact IS NOT NULL
                AND (CAST(rr.Likelihood AS int) * CAST(rr.Impact AS int)) >= 15
            )
      )
    GROUP BY c.CustomerID, c.CustomerName

    UNION ALL

    SELECT
        N'Supplier' AS EntityType,
        s.SupplierName AS EntityName,
        CAST(s.SupplierID AS bigint) AS EntityID,
        COUNT(DISTINCT p.ProjectID) AS ProjectCount
    FROM dbo.Project AS p
    INNER JOIN dbo.InventorySupplier AS s
        ON s.SupplierID = p.SupplierID
       AND s.IsDeleted = 0
    WHERE p.IsDeleted = 0
      AND p.OrganizationID = @OrganizationID
      AND p.SupplierID IS NOT NULL
      AND (
            (
              COALESCE(TRY_CONVERT(date, p.PredictedCompletionDate, 104), TRY_CONVERT(date, p.PredictedCompletionDate)) IS NOT NULL
              AND COALESCE(TRY_CONVERT(date, p.PlannedCompletionDate, 104), TRY_CONVERT(date, p.PlannedCompletionDate)) IS NOT NULL
              AND COALESCE(TRY_CONVERT(date, p.PredictedCompletionDate, 104), TRY_CONVERT(date, p.PredictedCompletionDate))
                    > COALESCE(TRY_CONVERT(date, p.PlannedCompletionDate, 104), TRY_CONVERT(date, p.PlannedCompletionDate))
            )
            OR
            (
              p.ActualCompletiondDate IS NULL
              AND COALESCE(TRY_CONVERT(date, p.PlannedCompletionDate, 104), TRY_CONVERT(date, p.PlannedCompletionDate)) IS NOT NULL
              AND COALESCE(TRY_CONVERT(date, p.PlannedCompletionDate, 104), TRY_CONVERT(date, p.PlannedCompletionDate)) < CAST(GETDATE() AS date)
            )
            OR EXISTS (
              SELECT 1
              FROM dbo.RaidRisk AS rr
              WHERE rr.ProjectID = p.ProjectID
                AND rr.IsDeleted = 0
                AND rr.Status = 1
                AND rr.Likelihood IS NOT NULL
                AND rr.Impact IS NOT NULL
                AND (CAST(rr.Likelihood AS int) * CAST(rr.Impact AS int)) >= 15
            )
      )
    GROUP BY s.SupplierID, s.SupplierName
) AS x
ORDER BY x.ProjectCount DESC, x.EntityType, x.EntityName;
