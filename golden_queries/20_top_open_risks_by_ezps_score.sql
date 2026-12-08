/*
  Intent: Which projects have the highest open risk scores (Q4a — critical risks threatening delivery)?
  EZPS RiskScore = product of Likelihood and Impact (1/3/5 scale); valid scores 1,3,9,15,25; rank all open, do not claim 9 is max.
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
    ON r.ProjectID = p.ProjectID AND r.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
  AND r.Status = 1
  AND r.Likelihood IN (1, 3, 5)
  AND r.Impact IN (1, 3, 5)
ORDER BY risk_score DESC, p.ProjectName, r.RiskID;
