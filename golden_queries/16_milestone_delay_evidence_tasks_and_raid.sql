/*
  Intent: Evidence for "why is this milestone delayed?" — tasks linked to the milestone plus open issues/risks.
  Replace @MilestoneID with a real MilestoneID from dbo.ProjectMilestones (see query 15). Not a causal
  narrative; it surfaces rows the user or summarize step can interpret.
*/
DECLARE @OrganizationID int = 1;
DECLARE @MilestoneID bigint = 1;  -- set to the milestone under review

SELECT
    p.ProjectID,
    p.ProjectName,
    m.MilestoneID,
    m.MilestoneName,
    m.MilestoneDate,
    t.TaskID,
    t.TaskName,
    t.IsTaskCompleted,
    i.IssueID,
    i.IssueDescription,
    r.RiskID,
    r.Description AS RiskDescription
FROM dbo.Project AS p
INNER JOIN dbo.ProjectMilestones AS m
    ON m.ProjectID = p.ProjectID
   AND m.IsDeleted = 0
INNER JOIN dbo.ProjectPhaseTask AS t
    ON t.MilestoneId = m.MilestoneID
   AND t.ProjectId = p.ProjectID
   AND t.IsDeleted = 0
LEFT JOIN dbo.RaidIssue AS i
    ON i.ProjectID = p.ProjectID
   AND i.TaskID = t.TaskID
   AND i.IsDeleted = 0
LEFT JOIN dbo.RaidRisk AS r
    ON r.ProjectID = p.ProjectID
   AND r.TaskID = t.TaskID
   AND r.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND m.MilestoneID = @MilestoneID
ORDER BY t.TaskID, i.IssueID, r.RiskID;
