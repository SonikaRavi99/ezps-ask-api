/*
  Intent: Which project phases generate the highest number of quality gate delays in CLOSED / archived projects?
  Definition (archive): gate closed LATE — actual close date after planned QGFinishDate.
  Actual close = ActualFinishDate of a Quality Gate / QG task when present; else MAX(ActualFinishDate)
  of completed tasks in the phase. NEVER use QGFinishDate < GETDATE() alone on archive — that counts
  nearly every archived phase (~UKPLC archive headcount, e.g. ~244 per phase) and is not a delay KPI.
*/
DECLARE @OrganizationID int = 1;

WITH PhaseActualClose AS (
    SELECT
        ph.PhaseID,
        ph.PhaseName,
        ph.ProjectID,
        COALESCE(
            TRY_CONVERT(date, ph.QGFinishDate, 104),
            TRY_CONVERT(date, ph.QGFinishDate)
        ) AS planned_qg_finish,
        COALESCE(
            (
                SELECT MAX(
                    COALESCE(
                        TRY_CONVERT(date, tqg.ActualFinishDate, 104),
                        TRY_CONVERT(date, tqg.ActualFinishDate)
                    )
                )
                FROM dbo.ProjectPhaseTask AS tqg
                WHERE tqg.PhaseID = ph.PhaseID
                  AND tqg.IsDeleted = 0
                  AND (
                        tqg.TaskName LIKE N'%Quality Gate%'
                        OR tqg.TaskName LIKE N'%QG%'
                      )
                  AND COALESCE(
                        TRY_CONVERT(date, tqg.ActualFinishDate, 104),
                        TRY_CONVERT(date, tqg.ActualFinishDate)
                      ) IS NOT NULL
            ),
            (
                SELECT MAX(
                    COALESCE(
                        TRY_CONVERT(date, t.ActualFinishDate, 104),
                        TRY_CONVERT(date, t.ActualFinishDate)
                    )
                )
                FROM dbo.ProjectPhaseTask AS t
                WHERE t.PhaseID = ph.PhaseID
                  AND t.IsDeleted = 0
                  AND t.IsTaskCompleted = 1
                  AND COALESCE(
                        TRY_CONVERT(date, t.ActualFinishDate, 104),
                        TRY_CONVERT(date, t.ActualFinishDate)
                      ) IS NOT NULL
            )
        ) AS actual_qg_close
    FROM dbo.ProjectPhase AS ph
    INNER JOIN dbo.Project AS p
        ON p.ProjectID = ph.ProjectID
    WHERE ph.IsDeleted = 0
      AND p.IsDeleted = 0
      AND p.OrganizationID = @OrganizationID
      AND p.IsArchived = 1
)
SELECT
    pac.PhaseName,
    COUNT(*) AS quality_gate_delay_count
FROM PhaseActualClose AS pac
WHERE pac.planned_qg_finish IS NOT NULL
  AND pac.actual_qg_close IS NOT NULL
  AND pac.actual_qg_close > pac.planned_qg_finish
GROUP BY pac.PhaseName
ORDER BY quality_gate_delay_count DESC, pac.PhaseName;
