/*
  Intent: Which milestone types account for most missed milestones?
  Milestone TYPE = ProjectMilestoneType.Name (not MilestoneName). Missed = task evidence:
  milestone date before today AND (incomplete linked tasks OR last ActualFinishDate after milestone date).
  NOT IsCustomerAccepted. Default inflight portfolio unless user asks archive.
  IMPORTANT: join ProjectMilestoneType ON Id only — do NOT filter mt.OrganisationId = tenant
  (type catalog is often OrganisationId=1 while projects are OrganizationID=87).
*/
DECLARE @OrganizationID int = 1;

WITH MilestoneDates AS (
    SELECT
        m.MilestoneID,
        m.ProjectMilestoneTypeId,
        COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate)) AS milestone_dt
    FROM dbo.ProjectMilestones AS m
    INNER JOIN dbo.Project AS p
        ON p.ProjectID = m.ProjectID
       AND p.IsDeleted = 0
       AND p.OrganizationID = @OrganizationID
       AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
    WHERE m.IsDeleted = 0
      AND COALESCE(TRY_CONVERT(date, m.MilestoneDate, 104), TRY_CONVERT(date, m.MilestoneDate)) IS NOT NULL
),
LinkedTaskEvidence AS (
    SELECT
        md.MilestoneID,
        md.ProjectMilestoneTypeId,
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
    GROUP BY md.MilestoneID, md.ProjectMilestoneTypeId, md.milestone_dt
),
Missed AS (
    SELECT
        lte.ProjectMilestoneTypeId
    FROM LinkedTaskEvidence AS lte
    WHERE lte.milestone_dt < CAST(GETDATE() AS date)
      AND (
            lte.incomplete_linked_tasks > 0
            OR lte.last_completed_finish_dt IS NULL
            OR lte.last_completed_finish_dt > lte.milestone_dt
          )
)
SELECT
    ISNULL(mt.Name, N'(no type)') AS milestone_type_name,
    ms.ProjectMilestoneTypeId AS milestone_type_id,
    COUNT(*) AS missed_milestone_count
FROM Missed AS ms
LEFT JOIN dbo.ProjectMilestoneType AS mt
    ON mt.Id = ms.ProjectMilestoneTypeId
   AND mt.IsDeleted = 0
GROUP BY ISNULL(mt.Name, N'(no type)'), ms.ProjectMilestoneTypeId
ORDER BY missed_milestone_count DESC, milestone_type_name;
