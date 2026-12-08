/*
  Intent: Which customers have projects that are becoming increasingly profitable?
  Live early-lifecycle (pre-Build / no PO): ActulBudgetSpend often NULL — say margin cannot be measured yet;
  do NOT conclude "no unprofitable projects" or invent increasing profit from planned Revenue/Budget alone.
  Prefer archive (or live with ActulBudgetSpend) for measurable actual_profit_margin =
  RevenueExVAT - ActulBudgetSpend. Without monthly spend history, report current measurable margins
  (not a false MoM "increasing" claim). Optional ProjectCost commercial signal: negative VarianceAgainstBudget = over budget.
*/
DECLARE @OrganizationID int = 1;

SELECT
    c.CustomerName,
    CASE WHEN p.IsArchived = 1 THEN N'Archive' ELSE N'Inflight' END AS portfolio_location,
    p.ProjectID,
    p.ProjectName,
    p.RevenueExVAT,
    p.ProjectBudgetExVAT,
    p.ActulBudgetSpend,
    (ISNULL(p.RevenueExVAT, 0) - ISNULL(p.ProjectBudgetExVAT, 0)) AS planned_profit_margin,
    CASE
        WHEN p.ActulBudgetSpend IS NULL THEN NULL
        ELSE (ISNULL(p.RevenueExVAT, 0) - ISNULL(p.ActulBudgetSpend, 0))
    END AS actual_profit_margin,
    CASE
        WHEN p.ActulBudgetSpend IS NULL THEN N'Cannot measure — no ActulBudgetSpend (often pre-Build / no PO yet)'
        ELSE N'Measurable actual margin'
    END AS margin_status
FROM dbo.Project AS p
LEFT JOIN dbo.Customer AS c
    ON c.CustomerID = p.CustomerID
   AND c.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND p.ActulBudgetSpend IS NOT NULL
ORDER BY actual_profit_margin DESC, c.CustomerName, p.ProjectName;
