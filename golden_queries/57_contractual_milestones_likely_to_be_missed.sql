/*
  Intent: Which contractual milestones are most likely to be missed? (predictive — open/future)
  RevenueValue > 0. Rank open/future milestones by linked overdue/threat tasks + open RAID.
  Separately do not treat already-past missed as "likely". Inflight default.
*/
DECLARE @OrganizationID int = 1;

SELECT
    p.ProjectID,
    p.ProjectName,
    m.MilestoneID,
    m.MilestoneName,
    COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate)) AS milestone_date,
    m.RevenueValue,
    COUNT(DISTINCT CASE
        WHEN t.IsTaskCompleted = 0 AND t.IsTaskStarted = 1
         AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) < CAST(GETDATE() AS date)
        THEN t.TaskID END) AS linked_overdue_tasks,
    COUNT(DISTINCT CASE WHEN ri.IssueID IS NOT NULL THEN ri.IssueID END) AS open_issues,
    COUNT(DISTINCT CASE WHEN rr.RiskID IS NOT NULL THEN rr.RiskID END) AS open_risks
FROM dbo.ProjectMilestones AS m
INNER JOIN dbo.Project AS p
    ON p.ProjectID = m.ProjectID
   AND p.IsDeleted = 0
   AND p.OrganizationID = @OrganizationID
   AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
LEFT JOIN dbo.ProjectPhaseTask AS t
    ON t.MilestoneId = m.MilestoneID AND t.IsDeleted = 0
LEFT JOIN dbo.RaidIssue AS ri
    ON ri.TaskID = t.TaskID AND ri.IsDeleted = 0 AND ri.Status = 1
LEFT JOIN dbo.RaidRisk AS rr
    ON rr.TaskID = t.TaskID AND rr.IsDeleted = 0 AND rr.Status = 1
WHERE m.IsDeleted = 0
  AND m.RevenueValue > 0
  AND COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate)) IS NOT NULL
  AND COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate)) >= CAST(GETDATE() AS date)
GROUP BY
    p.ProjectID, p.ProjectName, m.MilestoneID, m.MilestoneName,
    COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate)),
    m.RevenueValue
ORDER BY linked_overdue_tasks DESC, open_issues DESC, open_risks DESC, milestone_date, p.ProjectName;
