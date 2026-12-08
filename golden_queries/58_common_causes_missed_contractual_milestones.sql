/*
  Intent: What are the most common causes of missed contractual milestones?
  Contractual = RevenueValue > 0. Missed = past milestone date + task evidence (not IsCustomerAccepted).
  DD: RAID is NOT on the milestone — chain is Milestone → Task → open RAID on that task.
  Always return missed_contractual_milestone_count; LEFT JOIN RAID via tasks so zero RAID still yields
  a diagnostic row (do not INNER JOIN RAID and return empty).
*/
DECLARE @OrganizationID int = 1;

WITH MissedContractual AS (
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
      AND m.RevenueValue > 0
      AND COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate)) IS NOT NULL
      AND COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate))
          < CAST(GETDATE() AS date)
      AND (
            EXISTS (
                SELECT 1
                FROM dbo.ProjectPhaseTask AS t0
                WHERE t0.MilestoneId = m.MilestoneID
                  AND t0.IsDeleted = 0
                  AND t0.IsTaskCompleted = 0
            )
            OR EXISTS (
                SELECT 1
                FROM dbo.ProjectPhaseTask AS t1
                WHERE t1.MilestoneId = m.MilestoneID
                  AND t1.IsDeleted = 0
                  AND t1.IsTaskCompleted = 1
                  AND COALESCE(TRY_CONVERT(date, t1.ActualFinishDate, 104), TRY_CONVERT(date, t1.ActualFinishDate))
                      > COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate))
            )
            OR NOT EXISTS (
                SELECT 1
                FROM dbo.ProjectPhaseTask AS t2
                WHERE t2.MilestoneId = m.MilestoneID
                  AND t2.IsDeleted = 0
            )
          )
),
Causes AS (
    SELECT
        mc.MilestoneID,
        mc.ProjectID,
        N'Issue' AS cause_type,
        i.IssueDescription AS cause_description
    FROM MissedContractual AS mc
    INNER JOIN dbo.ProjectPhaseTask AS t
        ON t.MilestoneId = mc.MilestoneID AND t.IsDeleted = 0
    INNER JOIN dbo.RaidIssue AS i
        ON i.TaskID = t.TaskID AND i.ProjectID = mc.ProjectID
       AND i.IsDeleted = 0 AND i.Status = 1
    UNION ALL
    SELECT
        mc.MilestoneID,
        mc.ProjectID,
        N'Risk',
        r.Description
    FROM MissedContractual AS mc
    INNER JOIN dbo.ProjectPhaseTask AS t
        ON t.MilestoneId = mc.MilestoneID AND t.IsDeleted = 0
    INNER JOIN dbo.RaidRisk AS r
        ON r.TaskID = t.TaskID AND r.ProjectID = mc.ProjectID
       AND r.IsDeleted = 0 AND r.Status = 1
    UNION ALL
    SELECT
        mc.MilestoneID,
        mc.ProjectID,
        N'Dependency',
        d.Description
    FROM MissedContractual AS mc
    INNER JOIN dbo.ProjectPhaseTask AS t
        ON t.MilestoneId = mc.MilestoneID AND t.IsDeleted = 0
    INNER JOIN dbo.RaidDependency AS d
        ON d.TaskID = t.TaskID AND d.ProjectID = mc.ProjectID
       AND d.IsDeleted = 0 AND d.Status = 1
    UNION ALL
    SELECT
        mc.MilestoneID,
        mc.ProjectID,
        N'Assumption',
        a.Description
    FROM MissedContractual AS mc
    INNER JOIN dbo.ProjectPhaseTask AS t
        ON t.MilestoneId = mc.MilestoneID AND t.IsDeleted = 0
    INNER JOIN dbo.RaidAssumption AS a
        ON a.TaskID = t.TaskID AND a.ProjectID = mc.ProjectID
       AND a.IsDeleted = 0 AND a.Status = 1
)
SELECT
    ISNULL(c.cause_type, N'(no task-linked RAID)') AS cause_type,
    ISNULL(c.cause_description, N'No open risk/issue/dependency/assumption on tasks linked to the missed contractual milestone') AS cause_description,
    COUNT(DISTINCT mc.MilestoneID) AS missed_milestones_affected,
    (SELECT COUNT(*) FROM MissedContractual) AS total_missed_contractual_milestones,
    (SELECT COUNT(DISTINCT ProjectID) FROM MissedContractual) AS live_projects_with_missed_contractual
FROM MissedContractual AS mc
LEFT JOIN Causes AS c
    ON c.MilestoneID = mc.MilestoneID
   AND c.ProjectID = mc.ProjectID
GROUP BY
    ISNULL(c.cause_type, N'(no task-linked RAID)'),
    ISNULL(c.cause_description, N'No open risk/issue/dependency/assumption on tasks linked to the missed contractual milestone')
ORDER BY missed_milestones_affected DESC, cause_type, cause_description;
