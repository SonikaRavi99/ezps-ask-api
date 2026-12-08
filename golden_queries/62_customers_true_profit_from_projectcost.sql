/*
  Intent: Which customers consistently deliver profitable projects?
  DD: Revenue − ProjectBudgetExVAT is PLANNED profit only. True margin uses dbo.ProjectCost
  actuals (Budget / ActualCost / variance) — amount AND percent.
  Only projects with SUM(ActualCost) where ActualCost IS NOT NULL AND ActualCost > 0.
  Include live + archive (live often has no cost lines). Rank by true profit, show planned vs actual.
*/
DECLARE @OrganizationID int = 1;

WITH CostAgg AS (
    SELECT
        pc.ProjectID,
        SUM(pc.Budget) AS cost_planned_total,
        SUM(pc.ActualCost) AS cost_actual_total
    FROM dbo.ProjectCost AS pc
    WHERE pc.IsDeleted = 0
      AND pc.ActualCost IS NOT NULL
      AND pc.ActualCost > 0
    GROUP BY pc.ProjectID
),
ProjectProfit AS (
    SELECT
        p.ProjectID,
        p.CustomerID,
        p.RevenueExVAT,
        p.ProjectBudgetExVAT,
        ca.cost_planned_total,
        ca.cost_actual_total,
        (ISNULL(p.RevenueExVAT, 0) - ISNULL(p.ProjectBudgetExVAT, 0)) AS planned_profit_amount,
        (ISNULL(p.RevenueExVAT, 0) - ca.cost_actual_total) AS true_profit_amount,
        CAST(
            (ISNULL(p.RevenueExVAT, 0) - ca.cost_actual_total) * 100.0
            / NULLIF(p.RevenueExVAT, 0)
            AS decimal(10, 2)
        ) AS true_profit_percent
    FROM dbo.Project AS p
    INNER JOIN CostAgg AS ca
        ON ca.ProjectID = p.ProjectID
    WHERE p.IsDeleted = 0
      AND p.OrganizationID = @OrganizationID
)
SELECT
    ISNULL(c.CustomerName, N'(no customer)') AS customer_name,
    COUNT(*) AS projects_with_actual_cost,
    SUM(CASE WHEN pp.true_profit_amount > 0 THEN 1 ELSE 0 END) AS profitable_project_count,
    SUM(pp.true_profit_amount) AS total_true_profit_amount,
    CAST(
        AVG(pp.true_profit_percent)
        AS decimal(10, 2)
    ) AS average_true_profit_percent,
    SUM(pp.planned_profit_amount) AS total_planned_profit_amount,
    SUM(pp.cost_actual_total) AS total_actual_cost,
    SUM(pp.RevenueExVAT) AS total_revenue
FROM ProjectProfit AS pp
LEFT JOIN dbo.Customer AS c
    ON c.CustomerID = pp.CustomerID
   AND c.IsDeleted = 0
GROUP BY ISNULL(c.CustomerName, N'(no customer)')
ORDER BY total_true_profit_amount DESC, profitable_project_count DESC, customer_name;
