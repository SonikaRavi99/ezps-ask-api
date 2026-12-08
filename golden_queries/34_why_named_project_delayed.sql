/*
  Intent: Why was project Mutley 6k (or named project X) delayed?
  Return schedule dates + Rag, overdue/threat started tasks (not all incomplete), and open RAID on those tasks.
  Do NOT invent a missed_milestone_count from open future milestones — only past milestones failed by task evidence.
  Inflight by default. Prefer one evidence row per overdue/threat task with linked RAID when present.
*/
DECLARE @OrganizationID int = 1;
DECLARE @ProjectName nvarchar(200) = N'Mutley 6k';

SELECT
    p.ProjectID,
    p.ProjectName,
    p.Rag,
    p.StartDate AS project_start_date,
    p.PlannedCompletionDate,
    p.ExpectedCompletionDate,
    p.PredictedCompletionDate,
    p.ActualCompletiondDate,
    p.ProjectThreshold,
    (
        SELECT COUNT(*)
        FROM dbo.ProjectPhaseTask AS t0
        WHERE t0.ProjectId = p.ProjectID
          AND t0.IsDeleted = 0
          AND t0.IsTaskCompleted = 0
          AND t0.IsTaskStarted = 1
          AND t0.Status NOT IN (2)
          AND (
                COALESCE(TRY_CONVERT(date, t0.StartDate, 104), TRY_CONVERT(date, t0.StartDate)) IS NULL
                OR COALESCE(TRY_CONVERT(date, t0.StartDate, 104), TRY_CONVERT(date, t0.StartDate))
                    <= CAST(GETDATE() AS date)
              )
          AND COALESCE(TRY_CONVERT(date, t0.EndDate, 104), TRY_CONVERT(date, t0.EndDate)) IS NOT NULL
          AND COALESCE(TRY_CONVERT(date, t0.EndDate, 104), TRY_CONVERT(date, t0.EndDate))
              < CAST(GETDATE() AS date)
    ) AS overdue_started_task_count,
    (
        SELECT COUNT(*)
        FROM dbo.RaidIssue AS i0
        WHERE i0.ProjectID = p.ProjectID AND i0.IsDeleted = 0 AND i0.Status = 1
    ) AS open_issue_count,
    (
        SELECT COUNT(*)
        FROM dbo.RaidRisk AS r0
        WHERE r0.ProjectID = p.ProjectID AND r0.IsDeleted = 0 AND r0.Status = 1
    ) AS open_risk_count,
    t.TaskID,
    t.TaskName,
    ph.PhaseName,
    t.EndDate AS task_end_date,
    t.Status AS task_status,
    i.IssueDescription,
    r.Description AS risk_description
FROM dbo.Project AS p
LEFT JOIN dbo.ProjectPhaseTask AS t
    ON t.ProjectId = p.ProjectID
   AND t.IsDeleted = 0
   AND t.IsTaskCompleted = 0
   AND t.IsTaskStarted = 1
   AND t.Status NOT IN (2)
   AND (
         COALESCE(TRY_CONVERT(date, t.StartDate, 104), TRY_CONVERT(date, t.StartDate)) IS NULL
         OR COALESCE(TRY_CONVERT(date, t.StartDate, 104), TRY_CONVERT(date, t.StartDate))
             <= CAST(GETDATE() AS date)
       )
   AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate)) IS NOT NULL
   AND COALESCE(TRY_CONVERT(date, t.EndDate, 104), TRY_CONVERT(date, t.EndDate))
       < CAST(GETDATE() AS date)
LEFT JOIN dbo.ProjectPhase AS ph
    ON ph.PhaseID = t.PhaseID AND ph.IsDeleted = 0
LEFT JOIN dbo.RaidIssue AS i
    ON i.ProjectID = p.ProjectID AND i.TaskID = t.TaskID AND i.IsDeleted = 0 AND i.Status = 1
LEFT JOIN dbo.RaidRisk AS r
    ON r.ProjectID = p.ProjectID AND r.TaskID = t.TaskID AND r.IsDeleted = 0 AND r.Status = 1
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
  AND p.ProjectName = @ProjectName
ORDER BY t.TaskID, i.IssueID, r.RiskID;
