/*
  Intent: List inflight projects with missed milestones and task/RAID evidence (root cause if known).
  Inflight only. Missed = milestone date before today AND task finish evidence shows not met — NOT IsCustomerAccepted.
*/
DECLARE @OrganizationID int = 1;

WITH MilestoneDates AS (
    SELECT
        p.ProjectID,
        p.ProjectName,
        m.MilestoneID,
        m.MilestoneName,
        COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate)) AS milestone_dt
    FROM dbo.ProjectMilestones AS m
    INNER JOIN dbo.Project AS p
        ON p.ProjectID = m.ProjectID
       AND p.IsDeleted = 0
       AND p.OrganizationID = @OrganizationID
       AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
    WHERE m.IsDeleted = 0
),
LinkedTaskEvidence AS (
    SELECT
        md.ProjectID,
        md.ProjectName,
        md.MilestoneID,
        md.MilestoneName,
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
    GROUP BY md.ProjectID, md.ProjectName, md.MilestoneID, md.MilestoneName, md.milestone_dt
),
Missed AS (
    SELECT *
    FROM LinkedTaskEvidence AS lte
    WHERE lte.milestone_dt < CAST(GETDATE() AS date)
      AND (
            lte.incomplete_linked_tasks > 0
            OR lte.last_completed_finish_dt IS NULL
            OR lte.last_completed_finish_dt > lte.milestone_dt
          )
)
SELECT
    ms.ProjectID,
    ms.ProjectName,
    ms.MilestoneID,
    ms.MilestoneName,
    CONVERT(nvarchar(10), ms.milestone_dt, 104) AS milestone_date,
    ms.incomplete_linked_tasks,
    CONVERT(nvarchar(10), ms.last_completed_finish_dt, 104) AS last_task_finish_date,
    t.TaskID,
    t.TaskName,
    i.IssueDescription,
    r.Description AS risk_description
FROM Missed AS ms
LEFT JOIN dbo.ProjectPhaseTask AS t
    ON t.MilestoneId = ms.MilestoneID
   AND t.IsDeleted = 0
   AND t.IsTaskCompleted = 0
LEFT JOIN dbo.RaidIssue AS i
    ON i.ProjectID = ms.ProjectID
   AND i.TaskID = t.TaskID
   AND i.IsDeleted = 0
   AND i.Status = 1
LEFT JOIN dbo.RaidRisk AS r
    ON r.ProjectID = ms.ProjectID
   AND r.TaskID = t.TaskID
   AND r.IsDeleted = 0
   AND r.Status = 1
ORDER BY ms.ProjectName, ms.MilestoneName, t.TaskID;
