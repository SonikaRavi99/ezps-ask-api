/*
  Intent: Which project phases generate the LEAST number of quality gate delays (live/inflight default)?
  Return ALL six phase names with zero-fill so "least" is not just the only phase that had any delays.
  Same live QG-delay definition as 39_quality_gate_delays_by_phase_inflight.sql.
  For archived "least", use the archive actual-vs-planned definition from golden 40 with ORDER BY ASC.
*/
DECLARE @OrganizationID int = 1;

WITH PhaseNames AS (
    SELECT v.PhaseName, v.PhaseOrder
    FROM (VALUES
        (N'Initiate', 1),
        (N'Plan', 2),
        (N'Design', 3),
        (N'Build', 4),
        (N'Handover', 5),
        (N'Close', 6)
    ) AS v(PhaseName, PhaseOrder)
),
Delayed AS (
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
)
SELECT
    pn.PhaseName,
    ISNULL(d.quality_gate_delay_count, 0) AS quality_gate_delay_count
FROM PhaseNames AS pn
LEFT JOIN Delayed AS d
    ON d.PhaseName = pn.PhaseName
ORDER BY quality_gate_delay_count ASC, pn.PhaseOrder;
