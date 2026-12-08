/*
  Intent: What is the probability this project will complete on time?
  On-time to customer ≈ PredictedCompletionDate <= ExpectedCompletionDate (customer commit).
  Also show PlannedCompletionDate. Optional: PM historical on-time rate on archived similar projects.
  Do not invent a numeric probability without evidence columns.
*/
DECLARE @OrganizationID int = 1;
DECLARE @ProjectName nvarchar(200) = N'Alum Bay 19k';

SELECT
    p.ProjectID,
    p.ProjectName,
    p.Rag AS project_rag,
    p.StartDate AS project_start_date,
    p.PlannedCompletionDate,
    p.ExpectedCompletionDate AS customer_commit_date,
    p.PredictedCompletionDate,
    CASE
        WHEN COALESCE(TRY_CONVERT(date, p.PredictedCompletionDate, 104), TRY_CONVERT(date, p.PredictedCompletionDate)) IS NOT NULL
         AND COALESCE(TRY_CONVERT(date, p.ExpectedCompletionDate, 104), TRY_CONVERT(date, p.ExpectedCompletionDate)) IS NOT NULL
         AND COALESCE(TRY_CONVERT(date, p.PredictedCompletionDate, 104), TRY_CONVERT(date, p.PredictedCompletionDate))
             <= COALESCE(TRY_CONVERT(date, p.ExpectedCompletionDate, 104), TRY_CONVERT(date, p.ExpectedCompletionDate))
        THEN N'Predicted on/before customer commit'
        WHEN COALESCE(TRY_CONVERT(date, p.PredictedCompletionDate, 104), TRY_CONVERT(date, p.PredictedCompletionDate)) IS NOT NULL
         AND COALESCE(TRY_CONVERT(date, p.ExpectedCompletionDate, 104), TRY_CONVERT(date, p.ExpectedCompletionDate)) IS NOT NULL
        THEN N'Predicted after customer commit'
        ELSE N'Insufficient dates'
    END AS predicted_vs_customer_commit,
    u.FullName AS project_manager_name,
    (
        SELECT CAST(
            SUM(
                CASE
                    WHEN COALESCE(TRY_CONVERT(date, pa.ActualCompletiondDate, 104), TRY_CONVERT(date, pa.ActualCompletiondDate))
                         <= COALESCE(TRY_CONVERT(date, pa.ExpectedCompletionDate, 104), TRY_CONVERT(date, pa.ExpectedCompletionDate))
                    THEN 1.0 ELSE 0.0
                END
            ) * 100.0 / NULLIF(COUNT(*), 0)
            AS decimal(10, 2)
        )
        FROM dbo.Project AS pa
        WHERE pa.IsDeleted = 0
          AND pa.OrganizationID = @OrganizationID
          AND pa.IsArchived = 1
          AND pa.ProjectManager = p.ProjectManager
          AND COALESCE(TRY_CONVERT(date, pa.ActualCompletiondDate, 104), TRY_CONVERT(date, pa.ActualCompletiondDate)) IS NOT NULL
          AND COALESCE(TRY_CONVERT(date, pa.ExpectedCompletionDate, 104), TRY_CONVERT(date, pa.ExpectedCompletionDate)) IS NOT NULL
    ) AS pm_archive_on_time_rate_percent
FROM dbo.Project AS p
LEFT JOIN dbo.[User] AS u
    ON u.UserID = p.ProjectManager
   AND u.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND p.ProjectName = @ProjectName;
