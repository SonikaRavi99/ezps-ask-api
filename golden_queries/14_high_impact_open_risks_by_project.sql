/*
  Intent: Which projects contain high-severity open risks (EZPS score >=15 on 1/3/5 scale)?
  Note: maximum EZPS RiskScore is 25 (5×5), not 9. See also 20_top_open_risks_by_ezps_score.sql for full ranking.
*/
DECLARE @OrganizationID int = 1;

SELECT TOP (50)
    p.ProjectID,
    p.ProjectName,
    r.RiskID,
    r.Likelihood,
    r.Impact,
    (CAST(r.Likelihood AS int) * CAST(r.Impact AS int)) AS risk_score
FROM dbo.Project AS p
INNER JOIN dbo.RaidRisk AS r
    ON r.ProjectID = p.ProjectID
   AND r.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
  AND r.Status = 1
  AND r.Likelihood IN (1, 3, 5)
  AND r.Impact IN (1, 3, 5)
  AND (CAST(r.Likelihood AS int) * CAST(r.Impact AS int)) >= 15
ORDER BY risk_score DESC, p.ProjectName, r.RiskID;
