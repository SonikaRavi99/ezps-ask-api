/*
  Intent: For high-value projects, show archived/completed on-time delivery rate by project manager.
  Keep this separate from inflight risk posture (see companion query 38).
  High-value default: RevenueExVAT > 0 (adjust threshold if product defines a stricter cutoff).
*/
DECLARE @OrganizationID int = 1;

SELECT
    u.FullName AS project_manager_name,
    COUNT(*) AS archived_completed_high_value_projects,
    SUM(
        CASE
            WHEN COALESCE(TRY_CONVERT(date, p.ActualCompletiondDate, 104), TRY_CONVERT(date, p.ActualCompletiondDate)) IS NOT NULL
             AND COALESCE(TRY_CONVERT(date, p.ExpectedCompletionDate, 104), TRY_CONVERT(date, p.ExpectedCompletionDate)) IS NOT NULL
             AND COALESCE(TRY_CONVERT(date, p.ActualCompletiondDate, 104), TRY_CONVERT(date, p.ActualCompletiondDate))
                 <= COALESCE(TRY_CONVERT(date, p.ExpectedCompletionDate, 104), TRY_CONVERT(date, p.ExpectedCompletionDate))
            THEN 1
            ELSE 0
        END
    ) AS on_time_completed_count,
    CAST(
        SUM(
            CASE
                WHEN COALESCE(TRY_CONVERT(date, p.ActualCompletiondDate, 104), TRY_CONVERT(date, p.ActualCompletiondDate)) IS NOT NULL
                 AND COALESCE(TRY_CONVERT(date, p.ExpectedCompletionDate, 104), TRY_CONVERT(date, p.ExpectedCompletionDate)) IS NOT NULL
                 AND COALESCE(TRY_CONVERT(date, p.ActualCompletiondDate, 104), TRY_CONVERT(date, p.ActualCompletiondDate))
                     <= COALESCE(TRY_CONVERT(date, p.ExpectedCompletionDate, 104), TRY_CONVERT(date, p.ExpectedCompletionDate))
                THEN 1.0
                ELSE 0.0
            END
        ) * 100.0 / NULLIF(COUNT(*), 0)
        AS decimal(10, 2)
    ) AS on_time_completion_rate_percent
FROM dbo.Project AS p
INNER JOIN dbo.[User] AS u
    ON u.UserID = p.ProjectManager
   AND u.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND p.IsArchived = 1
  AND p.RevenueExVAT > 0
  AND COALESCE(TRY_CONVERT(date, p.ActualCompletiondDate, 104), TRY_CONVERT(date, p.ActualCompletiondDate)) IS NOT NULL
GROUP BY u.FullName
ORDER BY on_time_completion_rate_percent DESC,
         archived_completed_high_value_projects DESC,
         u.FullName;
