/*
  Intent: Which customers (business units) have the most milestones met vs missed?
  Met/missed from task ActualFinishDate vs milestone date — NOT IsCustomerAccepted. Inflight default.
*/
DECLARE @OrganizationID int = 1;

WITH MilestoneDates AS (
    SELECT
        p.ProjectID,
        ISNULL(c.CustomerName, N'(no customer)') AS customer_name,
        m.MilestoneID,
        COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate)) AS milestone_dt
    FROM dbo.ProjectMilestones AS m
    INNER JOIN dbo.Project AS p
        ON p.ProjectID = m.ProjectID
       AND p.IsDeleted = 0
       AND p.OrganizationID = @OrganizationID
       AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
    LEFT JOIN dbo.Customer AS c
        ON c.CustomerID = p.CustomerID
       AND c.IsDeleted = 0
       AND c.OrgnizationID = @OrganizationID
    WHERE m.IsDeleted = 0
      AND COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate)) IS NOT NULL
),
LinkedTaskEvidence AS (
    SELECT
        md.customer_name,
        md.MilestoneID,
        md.milestone_dt,
        SUM(CASE WHEN t.IsTaskCompleted = 0 THEN 1 ELSE 0 END) AS incomplete_linked_tasks,
        MAX(
            CASE
                WHEN t.IsTaskCompleted = 1
                THEN COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate))
                ELSE NULL
            END
        ) AS last_completed_finish_dt
    FROM MilestoneDates AS md
    LEFT JOIN dbo.ProjectPhaseTask AS t
        ON t.MilestoneId = md.MilestoneID
       AND t.IsDeleted = 0
    GROUP BY md.customer_name, md.MilestoneID, md.milestone_dt
),
Classified AS (
    SELECT
        lte.customer_name,
        CASE
            WHEN lte.milestone_dt >= CAST(GETDATE() AS date) THEN N'open'
            WHEN lte.incomplete_linked_tasks = 0
             AND lte.last_completed_finish_dt IS NOT NULL
             AND lte.last_completed_finish_dt <= lte.milestone_dt
            THEN N'met'
            WHEN lte.milestone_dt < CAST(GETDATE() AS date)
             AND (
                    lte.incomplete_linked_tasks > 0
                    OR lte.last_completed_finish_dt IS NULL
                    OR lte.last_completed_finish_dt > lte.milestone_dt
                 )
            THEN N'missed'
            ELSE N'open'
        END AS milestone_outcome
    FROM LinkedTaskEvidence AS lte
)
SELECT
    customer_name,
    SUM(CASE WHEN milestone_outcome = N'met' THEN 1 ELSE 0 END) AS milestones_met_count,
    SUM(CASE WHEN milestone_outcome = N'missed' THEN 1 ELSE 0 END) AS milestones_missed_count,
    SUM(CASE WHEN milestone_outcome = N'open' THEN 1 ELSE 0 END) AS milestones_open_count
FROM Classified
GROUP BY customer_name
ORDER BY milestones_missed_count DESC, milestones_met_count DESC, customer_name;
