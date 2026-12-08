/*
  Intent: Which active projects have the highest probability of missing their next milestone?
  Next milestone = soonest milestone that is NOT YET MET (task ActualFinishDate evidence) — exclude already-met.
  Rank by linked overdue/threat tasks + open RAID on that next open milestone.
  Also expose already_missed_milestone_count on the same project (DD: St Albans MSTN3 missed while MSTN4 later met;
  Barnstable MSTN1/MSTN3 missed while MSTN5 later met). Point-in-time risk ≠ guarantee.
  Do NOT INNER JOIN only overdue and return empty — always return next open milestone when one exists.
*/
DECLARE @OrganizationID int = 1;

WITH MilestoneStatus AS (
    SELECT
        p.ProjectID,
        p.ProjectName,
        p.PlannedCompletionDate,
        p.ExpectedCompletionDate,
        p.PredictedCompletionDate,
        m.MilestoneID,
        m.MilestoneName,
        COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate)) AS milestone_dt,
        CASE
            WHEN EXISTS (
                SELECT 1
                FROM dbo.ProjectPhaseTask AS t
                WHERE t.MilestoneId = m.MilestoneID
                  AND t.IsDeleted = 0
                  AND t.IsTaskCompleted = 1
            )
             AND NOT EXISTS (
                SELECT 1
                FROM dbo.ProjectPhaseTask AS t
                WHERE t.MilestoneId = m.MilestoneID
                  AND t.IsDeleted = 0
                  AND (
                        t.IsTaskCompleted = 0
                        OR COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate))
                           > COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate))
                      )
             )
            THEN N'met'
            WHEN COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate)) < CAST(GETDATE() AS date)
             AND (
                    EXISTS (
                        SELECT 1 FROM dbo.ProjectPhaseTask AS t
                        WHERE t.MilestoneId = m.MilestoneID AND t.IsDeleted = 0 AND t.IsTaskCompleted = 0
                    )
                    OR EXISTS (
                        SELECT 1 FROM dbo.ProjectPhaseTask AS t
                        WHERE t.MilestoneId = m.MilestoneID AND t.IsDeleted = 0 AND t.IsTaskCompleted = 1
                          AND COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate))
                              > COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate))
                    )
                    OR NOT EXISTS (
                        SELECT 1 FROM dbo.ProjectPhaseTask AS t
                        WHERE t.MilestoneId = m.MilestoneID AND t.IsDeleted = 0
                    )
                 )
            THEN N'missed'
            ELSE N'open'
        END AS milestone_status
    FROM dbo.Project AS p
    INNER JOIN dbo.ProjectMilestones AS m
        ON m.ProjectID = p.ProjectID AND m.IsDeleted = 0
    WHERE p.IsDeleted = 0
      AND p.OrganizationID = @OrganizationID
      AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
      AND COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate)) IS NOT NULL
),
NextOpen AS (
    SELECT
        ms.*,
        ROW_NUMBER() OVER (
            PARTITION BY ms.ProjectID
            ORDER BY ms.milestone_dt, ms.MilestoneID
        ) AS rn
    FROM MilestoneStatus AS ms
    WHERE ms.milestone_status = N'open'
),
AlreadyMissed AS (
    SELECT ProjectID, COUNT(*) AS already_missed_milestone_count
    FROM MilestoneStatus
    WHERE milestone_status = N'missed'
    GROUP BY ProjectID
)
SELECT
    n.ProjectID,
    n.ProjectName,
    n.PlannedCompletionDate,
    n.ExpectedCompletionDate,
    n.PredictedCompletionDate,
    n.MilestoneName AS next_milestone_name,
    CONVERT(nvarchar(10), n.milestone_dt, 104) AS next_milestone_date,
    ISNULL(am.already_missed_milestone_count, 0) AS already_missed_milestone_count,
    COUNT(DISTINCT CASE
        WHEN t.IsTaskCompleted = 0 AND t.IsTaskStarted = 1 AND t.Status NOT IN (2)
         AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) < CAST(GETDATE() AS date)
        THEN t.TaskID END) AS milestone_linked_overdue_tasks,
    COUNT(DISTINCT CASE
        WHEN t.IsTaskCompleted = 0 AND t.IsTaskStarted = 1
         AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) < CAST(GETDATE() AS date)
         AND DATEDIFF(day,
                COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)),
                CAST(GETDATE() AS date))
             >= CASE WHEN p.ProjectThreshold > 0 THEN p.ProjectThreshold ELSE 1 END
        THEN t.TaskID END) AS milestone_linked_threat_tasks,
    COUNT(DISTINCT CASE WHEN ri.IssueID IS NOT NULL THEN ri.IssueID END) AS open_issues_on_linked_tasks,
    COUNT(DISTINCT CASE WHEN rr.RiskID IS NOT NULL THEN rr.RiskID END) AS open_risks_on_linked_tasks
FROM NextOpen AS n
INNER JOIN dbo.Project AS p
    ON p.ProjectID = n.ProjectID
LEFT JOIN AlreadyMissed AS am
    ON am.ProjectID = n.ProjectID
LEFT JOIN dbo.ProjectPhaseTask AS t
    ON t.MilestoneId = n.MilestoneID AND t.IsDeleted = 0
LEFT JOIN dbo.RaidIssue AS ri
    ON ri.TaskID = t.TaskID AND ri.IsDeleted = 0 AND ri.Status = 1
LEFT JOIN dbo.RaidRisk AS rr
    ON rr.TaskID = t.TaskID AND rr.IsDeleted = 0 AND rr.Status = 1
WHERE n.rn = 1
GROUP BY
    n.ProjectID, n.ProjectName, n.PlannedCompletionDate, n.ExpectedCompletionDate,
    n.PredictedCompletionDate, n.MilestoneName, n.milestone_dt, am.already_missed_milestone_count,
    p.ProjectThreshold
ORDER BY
    milestone_linked_overdue_tasks DESC,
    milestone_linked_threat_tasks DESC,
    open_issues_on_linked_tasks DESC,
    open_risks_on_linked_tasks DESC,
    already_missed_milestone_count DESC,
    n.milestone_dt,
    n.ProjectName;
