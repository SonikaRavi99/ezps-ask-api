/*
  Intent: What is the probability this project manager will achieve milestones?
  Use met/missed from task ActualFinishDate vs MilestoneDate — NOT IsCustomerAccepted / unaccepted counts.
  Prefer archive history for the PM; report met_count, missed_count, open_count separately.
*/
DECLARE @OrganizationID int = 1;

SELECT
    u.FullName AS project_manager_name,
    CASE WHEN p.IsArchived = 1 THEN N'Archive' ELSE N'Inflight' END AS portfolio_location,
    COUNT(*) AS total_milestones,
    SUM(
        CASE
            WHEN COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate)) IS NOT NULL
             AND COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate)) < CAST(GETDATE() AS date)
             AND EXISTS (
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
            THEN 1 ELSE 0
        END
    ) AS missed_milestone_count,
    SUM(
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
            THEN 1 ELSE 0
        END
    ) AS met_milestone_count
FROM dbo.Project AS p
INNER JOIN dbo.[User] AS u
    ON u.UserID = p.ProjectManager
   AND u.IsDeleted = 0
   AND u.OrganisationID = @OrganizationID
INNER JOIN dbo.ProjectMilestones AS m
    ON m.ProjectID = p.ProjectID
   AND m.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
GROUP BY u.FullName, CASE WHEN p.IsArchived = 1 THEN N'Archive' ELSE N'Inflight' END
ORDER BY portfolio_location, missed_milestone_count DESC, met_milestone_count DESC, project_manager_name;
