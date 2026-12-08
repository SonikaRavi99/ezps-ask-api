/*
  Intent: List phases (names + order) for ONE project — change @ProjectID to a real ID from query 03.
*/
DECLARE @OrganizationID int = 1;
DECLARE @ProjectID int = 8;  -- e.g. Kinrara from your earlier result; change as needed

SELECT
    ph.PhaseOrder,
    ph.PhaseName,
    ph.PhaseStatus,
    ph.IsActive,
    ph.QualityGate
FROM dbo.ProjectPhase AS ph
INNER JOIN dbo.Project AS p
    ON p.ProjectID = ph.ProjectID
WHERE ph.IsDeleted = 0
  AND p.IsDeleted = 0
  AND p.OrganizationID = @OrganizationID
  AND p.ProjectID = @ProjectID
ORDER BY ph.PhaseOrder;
