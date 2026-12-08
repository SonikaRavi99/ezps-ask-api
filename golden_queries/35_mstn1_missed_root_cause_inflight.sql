/*
  Intent: What was the root cause of milestone MSTN1 (or named milestone) being missed?
  Inflight projects only unless user asks archive. Missed = past milestone date + task evidence
  (incomplete linked tasks OR last ActualFinishDate after milestone date) — NOT IsCustomerAccepted.
  Return task + open RAID evidence per missed milestone.
*/
DECLARE @OrganizationID int = 1;
DECLARE @MilestoneName nvarchar(200) = N'MSTN1';

WITH TargetMilestone AS (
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
      AND m.MilestoneName = @MilestoneName
),
MilestoneTaskSummary AS (
    SELECT
        tm.ProjectID,
        tm.ProjectName,
        tm.MilestoneID,
        tm.MilestoneName,
        tm.milestone_dt,
        SUM(CASE WHEN t.IsTaskCompleted = 0 THEN 1 ELSE 0 END) AS incomplete_linked_tasks,
        MAX(
            CASE
                WHEN t.IsTaskCompleted = 1
                THEN COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate))
                ELSE NULL
            END
        ) AS last_completed_finish_dt
    FROM TargetMilestone AS tm
    LEFT JOIN dbo.ProjectPhaseTask AS t
        ON t.MilestoneId = tm.MilestoneID
       AND t.IsDeleted = 0
    GROUP BY tm.ProjectID, tm.ProjectName, tm.MilestoneID, tm.MilestoneName, tm.milestone_dt
),
MissedMilestone AS (
    SELECT *
    FROM MilestoneTaskSummary AS mts
    WHERE mts.milestone_dt < CAST(GETDATE() AS date)
      AND (
            mts.incomplete_linked_tasks > 0
            OR mts.last_completed_finish_dt IS NULL
            OR mts.last_completed_finish_dt > mts.milestone_dt
          )
)
SELECT
    mm.ProjectID,
    mm.ProjectName,
    mm.MilestoneID,
    mm.MilestoneName,
    CONVERT(nvarchar(10), mm.milestone_dt, 104) AS milestone_date,
    mm.incomplete_linked_tasks,
    CONVERT(nvarchar(10), mm.last_completed_finish_dt, 104) AS last_task_finish_date,
    t.TaskID,
    t.TaskName,
    t.IsTaskCompleted,
    CONVERT(nvarchar(10), COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate)), 104)
        AS task_actual_finish_date,
    i.IssueDescription,
    r.Description AS risk_description,
    d.Description AS dependency_description
FROM MissedMilestone AS mm
LEFT JOIN dbo.ProjectPhaseTask AS t
    ON t.MilestoneId = mm.MilestoneID
   AND t.IsDeleted = 0
   AND (
         t.IsTaskCompleted = 0
         OR COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate))
            > mm.milestone_dt
       )
LEFT JOIN dbo.RaidIssue AS i
    ON i.ProjectID = mm.ProjectID AND i.TaskID = t.TaskID AND i.IsDeleted = 0 AND i.Status = 1
LEFT JOIN dbo.RaidRisk AS r
    ON r.ProjectID = mm.ProjectID AND r.TaskID = t.TaskID AND r.IsDeleted = 0 AND r.Status = 1
LEFT JOIN dbo.RaidDependency AS d
    ON d.ProjectID = mm.ProjectID AND d.TaskID = t.TaskID AND d.IsDeleted = 0 AND d.Status = 1
ORDER BY mm.ProjectName, t.TaskID;
