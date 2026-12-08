/*
  Intent: Which project managers demonstrate the highest delivery reliability?
  Search ALL Active + Archived completed projects (DD). On-time =
  ActualCompletiondDate <= ExpectedCompletionDate. Return both portfolios in one SELECT.
*/
DECLARE @OrganizationID int = 1;

SELECT
    u.FullName AS project_manager_name,
    COUNT(*) AS total_completed_projects,
    SUM(
        CASE
            WHEN COALESCE(TRY_CONVERT(date, p.ActualCompletiondDate, 104), TRY_CONVERT(date, p.ActualCompletiondDate)) IS NOT NULL
             AND COALESCE(TRY_CONVERT(date, p.ExpectedCompletionDate, 104), TRY_CONVERT(date, p.ExpectedCompletionDate)) IS NOT NULL
             AND COALESCE(TRY_CONVERT(date, p.ActualCompletiondDate, 104), TRY_CONVERT(date, p.ActualCompletiondDate))
                 <= COALESCE(TRY_CONVERT(date, p.ExpectedCompletionDate, 104), TRY_CONVERT(date, p.ExpectedCompletionDate))
            THEN 1 ELSE 0
        END
    ) AS on_time_completed_projects,
    CAST(
        SUM(
            CASE
                WHEN COALESCE(TRY_CONVERT(date, p.ActualCompletiondDate, 104), TRY_CONVERT(date, p.ActualCompletiondDate)) IS NOT NULL
                 AND COALESCE(TRY_CONVERT(date, p.ExpectedCompletionDate, 104), TRY_CONVERT(date, p.ExpectedCompletionDate)) IS NOT NULL
                 AND COALESCE(TRY_CONVERT(date, p.ActualCompletiondDate, 104), TRY_CONVERT(date, p.ActualCompletiondDate))
                     <= COALESCE(TRY_CONVERT(date, p.ExpectedCompletionDate, 104), TRY_CONVERT(date, p.ExpectedCompletionDate))
                THEN 1.0 ELSE 0.0
            END
        ) * 100.0 / NULLIF(COUNT(*), 0)
        AS decimal(10, 2)
    ) AS on_time_delivery_percentage
FROM dbo.Project AS p
INNER JOIN dbo.[User] AS u
    ON u.UserID = p.ProjectManager
   AND u.IsDeleted = 0
   AND u.OrganisationID = @OrganizationID
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND COALESCE(TRY_CONVERT(date, p.ActualCompletiondDate, 104), TRY_CONVERT(date, p.ActualCompletiondDate)) IS NOT NULL
  AND COALESCE(TRY_CONVERT(date, p.ExpectedCompletionDate, 104), TRY_CONVERT(date, p.ExpectedCompletionDate)) IS NOT NULL
GROUP BY u.FullName
ORDER BY on_time_delivery_percentage DESC, total_completed_projects DESC, project_manager_name;
