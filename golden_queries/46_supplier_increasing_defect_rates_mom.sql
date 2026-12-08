/*
  Intent: Which suppliers show increasing defect rates over time?
  QA failure (Edit Project Cost): IsSpecificationMet=0 OR IsDefectFree=0 OR IsQuantityMet=0.
  NOT ProjectDefect / RaidIssue. Include archive. MoM rate with LAG; prior month must be IS NOT NULL.
  Also expose Budget/ActualCost/VarianceAgainstBudget for commercial follow-ups (over budget = negative variance).
*/
DECLARE @OrganizationID int = 1;

WITH CostLines AS (
    SELECT
        pc.SupplierId,
        DATEFROMPARTS(
            YEAR(COALESCE(
                TRY_CONVERT(date, pc.ActualDeliveryDate, 104),
                TRY_CONVERT(date, pc.ActualDeliveryDate),
                pc.UpdatedDate
            )),
            MONTH(COALESCE(
                TRY_CONVERT(date, pc.ActualDeliveryDate, 104),
                TRY_CONVERT(date, pc.ActualDeliveryDate),
                pc.UpdatedDate
            )),
            1
        ) AS cost_month,
        CASE
            WHEN pc.IsSpecificationMet = 0 OR pc.IsDefectFree = 0 OR pc.IsQuantityMet = 0 THEN 1
            ELSE 0
        END AS is_qa_failure
    FROM dbo.ProjectCost AS pc
    INNER JOIN dbo.Project AS p
        ON p.ProjectID = pc.ProjectID
       AND p.IsDeleted = 0
       AND p.OrganizationID = @OrganizationID
    WHERE pc.IsDeleted = 0
      AND pc.SupplierId IS NOT NULL
),
Monthly AS (
    SELECT
        cl.SupplierId,
        cl.cost_month,
        COUNT(*) AS cost_line_count,
        SUM(cl.is_qa_failure) AS qa_failure_line_count,
        CAST(SUM(cl.is_qa_failure) * 1.0 / NULLIF(COUNT(*), 0) AS decimal(10, 4)) AS qa_failure_rate
    FROM CostLines AS cl
    WHERE cl.cost_month IS NOT NULL
    GROUP BY cl.SupplierId, cl.cost_month
),
WithPrior AS (
    SELECT
        m.SupplierId,
        m.cost_month,
        m.cost_line_count,
        m.qa_failure_line_count,
        m.qa_failure_rate,
        LAG(m.qa_failure_rate) OVER (
            PARTITION BY m.SupplierId
            ORDER BY m.cost_month
        ) AS prior_month_qa_failure_rate
    FROM Monthly AS m
)
SELECT
    s.SupplierID,
    s.SupplierName,
    wp.cost_month,
    wp.cost_line_count,
    wp.qa_failure_line_count,
    wp.qa_failure_rate AS current_month_qa_failure_rate,
    wp.prior_month_qa_failure_rate,
    (wp.qa_failure_rate - wp.prior_month_qa_failure_rate) AS qa_failure_rate_increase
FROM WithPrior AS wp
INNER JOIN dbo.InventorySupplier AS s
    ON s.SupplierID = wp.SupplierId
   AND s.IsDeleted = 0
WHERE wp.prior_month_qa_failure_rate IS NOT NULL
  AND wp.qa_failure_rate > wp.prior_month_qa_failure_rate
ORDER BY qa_failure_rate_increase DESC, wp.qa_failure_rate DESC, s.SupplierName;
