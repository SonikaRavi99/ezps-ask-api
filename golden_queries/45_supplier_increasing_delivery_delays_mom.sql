/*
  Intent: Which suppliers show increasing delivery delays over time?
  Late delivery = ProjectCost ActualDeliveryDate > PlannedDeliveryDate by 1+ day (Edit Project Cost UI).
  NOT Project.ActualCompletiondDate vs ExpectedCompletionDate. Include archive (live often has no cost lines).
  MoM: compare late_line_count to prior month via LAG(...); require prior month IS NOT NULL (no LAG default 0).
  DD preferred wording also covers: most delays over past month / 3 / 6 months — see HAVING month filter variant.
*/
DECLARE @OrganizationID int = 1;

WITH LateLines AS (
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
        ) AS delivery_month
    FROM dbo.ProjectCost AS pc
    INNER JOIN dbo.Project AS p
        ON p.ProjectID = pc.ProjectID
       AND p.IsDeleted = 0
       AND p.OrganizationID = @OrganizationID
    WHERE pc.IsDeleted = 0
      AND pc.SupplierId IS NOT NULL
      AND COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate)) IS NOT NULL
      AND COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate)) IS NOT NULL
      AND COALESCE(TRY_CONVERT(date, pc.ActualDeliveryDate, 104), TRY_CONVERT(date, pc.ActualDeliveryDate))
          > COALESCE(TRY_CONVERT(date, pc.PlannedDeliveryDate, 104), TRY_CONVERT(date, pc.PlannedDeliveryDate))
),
Monthly AS (
    SELECT
        ll.SupplierId,
        ll.delivery_month,
        COUNT(*) AS late_delivery_line_count
    FROM LateLines AS ll
    WHERE ll.delivery_month IS NOT NULL
    GROUP BY ll.SupplierId, ll.delivery_month
),
WithPrior AS (
    SELECT
        m.SupplierId,
        m.delivery_month,
        m.late_delivery_line_count,
        LAG(m.late_delivery_line_count) OVER (
            PARTITION BY m.SupplierId
            ORDER BY m.delivery_month
        ) AS prior_month_late_count
    FROM Monthly AS m
)
SELECT
    s.SupplierID,
    s.SupplierName,
    wp.delivery_month,
    wp.late_delivery_line_count AS current_month_late_count,
    wp.prior_month_late_count,
    (wp.late_delivery_line_count - wp.prior_month_late_count) AS late_count_increase
FROM WithPrior AS wp
INNER JOIN dbo.InventorySupplier AS s
    ON s.SupplierID = wp.SupplierId
   AND s.IsDeleted = 0
WHERE wp.prior_month_late_count IS NOT NULL
  AND wp.late_delivery_line_count > wp.prior_month_late_count
ORDER BY late_count_increase DESC, wp.late_delivery_line_count DESC, s.SupplierName;
