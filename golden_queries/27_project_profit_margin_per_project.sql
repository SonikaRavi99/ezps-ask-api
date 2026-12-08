/*
  Intent: Which live projects have the largest profitability variance (planned vs actual margin)?
  Per-project — do NOT sum all projects into one ProjectTypeID bucket. Actual margin needs ActulBudgetSpend
  or ProjectCost; NULL/zero spend means "cannot measure actual margin yet", not zero variance.
*/
DECLARE @OrganizationID int = 1;

SELECT
    p.ProjectID,
    p.ProjectName,
    p.ProjectTypeID,
    p.RevenueExVAT,
    p.ProjectBudgetExVAT,
    p.ActulBudgetSpend,
    (ISNULL(p.RevenueExVAT, 0) - ISNULL(p.ProjectBudgetExVAT, 0)) AS planned_profit_margin,
    CASE
        WHEN p.ActulBudgetSpend IS NULL THEN NULL
        ELSE (ISNULL(p.RevenueExVAT, 0) - ISNULL(p.ActulBudgetSpend, 0))
    END AS actual_profit_margin,
    CASE
        WHEN p.ActulBudgetSpend IS NULL THEN NULL
        ELSE ABS(
            (ISNULL(p.RevenueExVAT, 0) - ISNULL(p.ProjectBudgetExVAT, 0))
            - (ISNULL(p.RevenueExVAT, 0) - ISNULL(p.ActulBudgetSpend, 0))
        )
    END AS profitability_variance
FROM dbo.Project AS p
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
ORDER BY
    CASE WHEN p.ActulBudgetSpend IS NULL THEN 1 ELSE 0 END,
    profitability_variance DESC,
    p.ProjectName;
