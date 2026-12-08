/*
  Intent: Which project phases generate the highest (or least) number of quality gate delays — LIVE/inflight?
  Definition (live): planned QGFinishDate is before today on an inflight project phase that still has an
  open/active gate (IsQGActive=1 OR IsActive=1 OR no ActualFinishDate on a Quality Gate / QG task).
  Do NOT use this pattern for archived projects (planned dates in the past would count every phase).
*/
DECLARE @OrganizationID int = 1;

SELECT
    ph.PhaseName,
    COUNT(*) AS quality_gate_delay_count
FROM dbo.Project AS p
INNER JOIN dbo.ProjectPhase AS ph
    ON ph.ProjectID = p.ProjectID
   AND ph.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
  AND COALESCE(TRY_CONVERT(date, ph.QGFinishDate, 104), TRY_CONVERT(date, ph.QGFinishDate)) IS NOT NULL
  AND COALESCE(TRY_CONVERT(date, ph.QGFinishDate, 104), TRY_CONVERT(date, ph.QGFinishDate))
      < CAST(GETDATE() AS date)
  AND (
        ph.IsQGActive = 1
        OR ph.IsActive = 1
        OR NOT EXISTS (
            SELECT 1
            FROM dbo.ProjectPhaseTask AS t
            WHERE t.PhaseID = ph.PhaseID
              AND t.IsDeleted = 0
              AND (
                    t.TaskName LIKE N'%Quality Gate%'
                    OR t.TaskName LIKE N'%QG%'
                  )
              AND t.IsTaskCompleted = 1
              AND COALESCE(TRY_CONVERT(date, t.ActualFinishDate, 104), TRY_CONVERT(date, t.ActualFinishDate)) IS NOT NULL
        )
      )
GROUP BY ph.PhaseName
ORDER BY quality_gate_delay_count DESC, ph.PhaseName;
