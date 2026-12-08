"""Deterministic Query Compiler: QueryPlan + MetricDef → T-SQL."""

from __future__ import annotations

from collections.abc import Callable

from app.governance_sql import project_portfolio_where_clause
from app.planner.query_plan import QueryPlan
from app.semantic import MetricDef, SemanticCatalog, get_semantic_catalog
from app.settings import Settings

CompilerFn = Callable[[QueryPlan, MetricDef, int, Settings], str]


def _scope_sql(settings: Settings, scope: str | None, alias: str = "p") -> str:
    s = (scope or "live").strip().lower()
    if s == "live":
        s = "inflight"
    return project_portfolio_where_clause(settings, alias, scope=s)


def _date_expr(col: str) -> str:
    return f"COALESCE(TRY_CONVERT(date, {col}, 104), TRY_CONVERT(date, {col}))"


def compile_supplier_late_deliveries(
    plan: QueryPlan, metric: MetricDef, organization_id: int, settings: Settings
) -> str:
    portfolio = _scope_sql(settings, plan.scope)
    return f"""SELECT
    s.SupplierID,
    s.SupplierName,
    COUNT(*) AS cost_line_count,
    SUM(
        CASE
            WHEN {_date_expr('pc.ActualDeliveryDate')} IS NOT NULL
             AND {_date_expr('pc.PlannedDeliveryDate')} IS NOT NULL
             AND {_date_expr('pc.ActualDeliveryDate')} > {_date_expr('pc.PlannedDeliveryDate')}
            THEN 1 ELSE 0
        END
    ) AS late_delivery_line_count
FROM dbo.ProjectCost AS pc
INNER JOIN dbo.Project AS p
    ON p.ProjectID = pc.ProjectID
   AND p.IsDeleted = 0
   AND p.OrganizationID = {organization_id}
   AND {portfolio}
INNER JOIN dbo.InventorySupplier AS s
    ON s.SupplierID = pc.SupplierId
   AND s.IsDeleted = 0
WHERE pc.IsDeleted = 0
  AND pc.SupplierId IS NOT NULL
GROUP BY s.SupplierID, s.SupplierName
HAVING SUM(
    CASE
        WHEN {_date_expr('pc.ActualDeliveryDate')} IS NOT NULL
         AND {_date_expr('pc.PlannedDeliveryDate')} IS NOT NULL
         AND {_date_expr('pc.ActualDeliveryDate')} > {_date_expr('pc.PlannedDeliveryDate')}
        THEN 1 ELSE 0
    END
) > 0
ORDER BY late_delivery_line_count DESC, s.SupplierName"""


def compile_qa_failure(
    plan: QueryPlan, metric: MetricDef, organization_id: int, settings: Settings
) -> str:
    portfolio = _scope_sql(settings, plan.scope)
    return f"""SELECT
    s.SupplierID,
    s.SupplierName,
    COUNT(*) AS cost_line_count,
    SUM(
        CASE
            WHEN pc.IsSpecificationMet = 0 OR pc.IsDefectFree = 0 OR pc.IsQuantityMet = 0
            THEN 1 ELSE 0
        END
    ) AS qa_failure_line_count
FROM dbo.ProjectCost AS pc
INNER JOIN dbo.Project AS p
    ON p.ProjectID = pc.ProjectID
   AND p.IsDeleted = 0
   AND p.OrganizationID = {organization_id}
   AND {portfolio}
INNER JOIN dbo.InventorySupplier AS s
    ON s.SupplierID = pc.SupplierId
   AND s.IsDeleted = 0
WHERE pc.IsDeleted = 0
  AND pc.SupplierId IS NOT NULL
GROUP BY s.SupplierID, s.SupplierName
ORDER BY qa_failure_line_count DESC, s.SupplierName"""


def compile_true_profit(
    plan: QueryPlan, metric: MetricDef, organization_id: int, settings: Settings
) -> str:
    portfolio = _scope_sql(settings, plan.scope)
    dims = set(plan.dimensions or [])
    if "project" in dims and "customer" not in dims and "project_manager" not in dims:
        return f"""WITH CostAgg AS (
    SELECT
        pc.ProjectID,
        SUM(pc.Budget) AS cost_planned_total,
        SUM(pc.ActualCost) AS cost_actual_total
    FROM dbo.ProjectCost AS pc
    WHERE pc.IsDeleted = 0
      AND pc.ActualCost IS NOT NULL
      AND pc.ActualCost > 0
    GROUP BY pc.ProjectID
)
SELECT
    p.ProjectID,
    p.ProjectName,
    ISNULL(c.CustomerName, N'(no customer)') AS customer_name,
    (ISNULL(p.RevenueExVAT, 0) - ca.cost_actual_total) AS actual_profit_margin_amount,
    CAST(
        (ISNULL(p.RevenueExVAT, 0) - ca.cost_actual_total) * 100.0
        / NULLIF(p.RevenueExVAT, 0)
        AS decimal(10, 2)
    ) AS actual_profit_margin_percent,
    (ISNULL(p.RevenueExVAT, 0) - ISNULL(p.ProjectBudgetExVAT, 0)) AS planned_profit_amount,
    ca.cost_actual_total AS total_actual_cost,
    p.RevenueExVAT AS total_revenue
FROM dbo.Project AS p
INNER JOIN CostAgg AS ca ON ca.ProjectID = p.ProjectID
LEFT JOIN dbo.Customer AS c
    ON c.CustomerID = p.CustomerID
   AND c.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = {organization_id}
  AND {portfolio}
ORDER BY actual_profit_margin_amount DESC, p.ProjectName"""

    if "project_manager" in dims and "customer" not in dims:
        return f"""WITH CostAgg AS (
    SELECT pc.ProjectID, SUM(pc.ActualCost) AS cost_actual_total
    FROM dbo.ProjectCost AS pc
    WHERE pc.IsDeleted = 0 AND pc.ActualCost IS NOT NULL AND pc.ActualCost > 0
    GROUP BY pc.ProjectID
)
SELECT
    ISNULL(u.FullName, N'(no project manager)') AS project_manager_name,
    COUNT(*) AS projects_with_actual_cost,
    SUM(CASE WHEN (ISNULL(p.RevenueExVAT, 0) - ca.cost_actual_total) > 0 THEN 1 ELSE 0 END) AS profitable_project_count,
    SUM(ISNULL(p.RevenueExVAT, 0) - ca.cost_actual_total) AS actual_profit_margin_amount,
    CAST(AVG(
        (ISNULL(p.RevenueExVAT, 0) - ca.cost_actual_total) * 100.0 / NULLIF(p.RevenueExVAT, 0)
    ) AS decimal(10, 2)) AS actual_profit_margin_percent
FROM dbo.Project AS p
INNER JOIN CostAgg AS ca ON ca.ProjectID = p.ProjectID
LEFT JOIN dbo.[User] AS u ON u.UserID = p.ProjectManager AND u.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = {organization_id}
  AND {portfolio}
GROUP BY ISNULL(u.FullName, N'(no project manager)')
ORDER BY actual_profit_margin_amount DESC, profitable_project_count DESC, project_manager_name"""

    return f"""WITH CostAgg AS (
    SELECT
        pc.ProjectID,
        SUM(pc.Budget) AS cost_planned_total,
        SUM(pc.ActualCost) AS cost_actual_total
    FROM dbo.ProjectCost AS pc
    WHERE pc.IsDeleted = 0
      AND pc.ActualCost IS NOT NULL
      AND pc.ActualCost > 0
    GROUP BY pc.ProjectID
),
ProjectProfit AS (
    SELECT
        p.ProjectID,
        p.CustomerID,
        p.RevenueExVAT,
        p.ProjectBudgetExVAT,
        ca.cost_planned_total,
        ca.cost_actual_total,
        (ISNULL(p.RevenueExVAT, 0) - ISNULL(p.ProjectBudgetExVAT, 0)) AS planned_profit_amount,
        (ISNULL(p.RevenueExVAT, 0) - ca.cost_actual_total) AS actual_profit_margin_amount,
        CAST(
            (ISNULL(p.RevenueExVAT, 0) - ca.cost_actual_total) * 100.0
            / NULLIF(p.RevenueExVAT, 0)
            AS decimal(10, 2)
        ) AS actual_profit_margin_percent
    FROM dbo.Project AS p
    INNER JOIN CostAgg AS ca ON ca.ProjectID = p.ProjectID
    WHERE p.IsDeleted = 0
      AND p.OrganizationID = {organization_id}
      AND {portfolio}
)
SELECT
    ISNULL(c.CustomerName, N'(no customer)') AS customer_name,
    COUNT(*) AS projects_with_actual_cost,
    SUM(CASE WHEN pp.actual_profit_margin_amount > 0 THEN 1 ELSE 0 END) AS profitable_project_count,
    SUM(pp.actual_profit_margin_amount) AS actual_profit_margin_amount,
    CAST(AVG(pp.actual_profit_margin_percent) AS decimal(10, 2)) AS actual_profit_margin_percent,
    SUM(pp.planned_profit_amount) AS total_planned_profit_amount,
    SUM(pp.cost_actual_total) AS total_actual_cost,
    SUM(pp.RevenueExVAT) AS total_revenue
FROM ProjectProfit AS pp
LEFT JOIN dbo.Customer AS c
    ON c.CustomerID = pp.CustomerID
   AND c.IsDeleted = 0
GROUP BY ISNULL(c.CustomerName, N'(no customer)')
ORDER BY actual_profit_margin_amount DESC, profitable_project_count DESC, customer_name"""


def compile_cost_commitment(
    plan: QueryPlan, metric: MetricDef, organization_id: int, settings: Settings
) -> str:
    portfolio = _scope_sql(settings, plan.scope)
    return f"""SELECT
    s.SupplierID,
    s.SupplierName,
    COUNT(*) AS total_cost_lines_with_actuals,
    SUM(
        CASE
            WHEN pc.ActualCost <= pc.Budget
             AND ISNULL(pc.VarianceAgainstBudget, 0) >= 0
            THEN 1 ELSE 0
        END
    ) AS met_cost_commitment_lines,
    CAST(
        SUM(
            CASE
                WHEN pc.ActualCost <= pc.Budget
                 AND ISNULL(pc.VarianceAgainstBudget, 0) >= 0
                THEN 1.0 ELSE 0.0
            END
        ) / NULLIF(COUNT(*), 0)
        AS decimal(10, 4)
    ) AS cost_commitment_rate,
    SUM(pc.Budget) AS total_planned_cost,
    SUM(pc.ActualCost) AS total_actual_cost,
    SUM(pc.ActualCost) - SUM(pc.Budget) AS total_cost_variation
FROM dbo.ProjectCost AS pc
INNER JOIN dbo.Project AS p
    ON p.ProjectID = pc.ProjectID
   AND p.IsDeleted = 0
   AND p.OrganizationID = {organization_id}
   AND {portfolio}
INNER JOIN dbo.InventorySupplier AS s
    ON s.SupplierID = pc.SupplierId
   AND s.IsDeleted = 0
WHERE pc.IsDeleted = 0
  AND pc.SupplierId IS NOT NULL
  AND pc.Budget IS NOT NULL
  AND pc.ActualCost IS NOT NULL
  AND pc.ActualCost > 0
GROUP BY s.SupplierID, s.SupplierName
HAVING COUNT(*) > 0
ORDER BY cost_commitment_rate DESC, met_cost_commitment_lines DESC, total_cost_lines_with_actuals DESC, s.SupplierName"""


def _phase_values_sql(settings: Settings) -> str:
    raw = settings.project_phase_names_ordered.strip() or (
        "Initiate,Plan,Design,Build,Handover,Close"
    )
    names = [n.strip() for n in raw.split(",") if n.strip()]
    if not names:
        names = ["Initiate", "Plan", "Design", "Build", "Handover", "Close"]
    return ", ".join(f"(N'{n.replace(chr(39), chr(39)*2)}', {i})" for i, n in enumerate(names, 1))


def compile_quality_gate_delay(
    plan: QueryPlan, metric: MetricDef, organization_id: int, settings: Settings
) -> str:
    scope = (plan.scope or "live").lower()
    least = any("asc" in x.lower() for x in (plan.order_by or []))
    order = "ASC" if least else "DESC"
    phase_values = _phase_values_sql(settings)
    if scope == "archive":
        delayed = f"""SELECT
    ph.PhaseName,
    COUNT(*) AS quality_gate_delay_count
FROM dbo.Project AS p
INNER JOIN dbo.ProjectPhase AS ph
    ON ph.ProjectID = p.ProjectID
   AND ph.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = {organization_id}
  AND p.IsArchived = 1
  AND {_date_expr('ph.QGFinishDate')} IS NOT NULL
  AND EXISTS (
        SELECT 1
        FROM dbo.ProjectPhaseTask AS t
        WHERE t.PhaseID = ph.PhaseID
          AND t.IsDeleted = 0
          AND (t.TaskName LIKE N'%Quality Gate%' OR t.TaskName LIKE N'%QG%')
          AND t.IsTaskCompleted = 1
          AND {_date_expr('t.ActualFinishDate')} IS NOT NULL
          AND {_date_expr('t.ActualFinishDate')} > {_date_expr('ph.QGFinishDate')}
      )
GROUP BY ph.PhaseName"""
    else:
        delayed = f"""SELECT
    ph.PhaseName,
    COUNT(*) AS quality_gate_delay_count
FROM dbo.Project AS p
INNER JOIN dbo.ProjectPhase AS ph
    ON ph.ProjectID = p.ProjectID
   AND ph.IsDeleted = 0
WHERE p.IsDeleted = 0
  AND p.OrganizationID = {organization_id}
  AND (p.IsArchived = 0 OR p.IsArchived IS NULL)
  AND {_date_expr('ph.QGFinishDate')} IS NOT NULL
  AND {_date_expr('ph.QGFinishDate')} < CAST(GETDATE() AS date)
  AND (
        ph.IsQGActive = 1
        OR ph.IsActive = 1
        OR NOT EXISTS (
            SELECT 1
            FROM dbo.ProjectPhaseTask AS t
            WHERE t.PhaseID = ph.PhaseID
              AND t.IsDeleted = 0
              AND (t.TaskName LIKE N'%Quality Gate%' OR t.TaskName LIKE N'%QG%')
              AND t.IsTaskCompleted = 1
              AND {_date_expr('t.ActualFinishDate')} IS NOT NULL
        )
      )
GROUP BY ph.PhaseName"""
    return f"""SELECT
    pc.PhaseName,
    ISNULL(d.quality_gate_delay_count, 0) AS quality_gate_delay_count
FROM (VALUES {phase_values}) AS pc(PhaseName, PhaseOrder)
LEFT JOIN (
{delayed}
) AS d
    ON d.PhaseName = pc.PhaseName
ORDER BY quality_gate_delay_count {order}, pc.PhaseOrder, pc.PhaseName"""


def compile_supplier_quality_by_pm(
    plan: QueryPlan, metric: MetricDef, organization_id: int, settings: Settings
) -> str:
    portfolio = _scope_sql(settings, plan.scope)
    return f"""SELECT
    ISNULL(u.FullName, N'(no project manager)') AS project_manager_name,
    s.SupplierID,
    s.SupplierName,
    COUNT(*) AS total_cost_line_count,
    SUM(
        CASE
            WHEN pc.IsSpecificationMet = 1 AND pc.IsDefectFree = 1 AND pc.IsQuantityMet = 1
            THEN 1 ELSE 0
        END
    ) AS fully_compliant_line_count,
    SUM(
        CASE
            WHEN {_date_expr('pc.PlannedDeliveryDate')} IS NOT NULL
             AND {_date_expr('pc.ActualDeliveryDate')} IS NOT NULL
             AND {_date_expr('pc.ActualDeliveryDate')} <= {_date_expr('pc.PlannedDeliveryDate')}
            THEN 1 ELSE 0
        END
    ) AS on_time_delivery_line_count,
    SUM(
        CASE
            WHEN pc.ActualCost IS NOT NULL AND pc.ActualCost > 0
             AND pc.Budget IS NOT NULL
             AND pc.ActualCost <= pc.Budget
             AND ISNULL(pc.VarianceAgainstBudget, 0) >= 0
            THEN 1 ELSE 0
        END
    ) AS on_budget_line_count,
    CAST(
        SUM(
            CASE WHEN pc.IsSpecificationMet = 1 THEN 1 ELSE 0 END
            + CASE WHEN pc.IsDefectFree = 1 THEN 1 ELSE 0 END
            + CASE WHEN pc.IsQuantityMet = 1 THEN 1 ELSE 0 END
            + CASE
                WHEN {_date_expr('pc.PlannedDeliveryDate')} IS NOT NULL
                 AND {_date_expr('pc.ActualDeliveryDate')} IS NOT NULL
                 AND {_date_expr('pc.ActualDeliveryDate')} <= {_date_expr('pc.PlannedDeliveryDate')}
                THEN 1 ELSE 0
              END
            + CASE
                WHEN pc.ActualCost IS NOT NULL AND pc.ActualCost > 0
                 AND pc.Budget IS NOT NULL
                 AND pc.ActualCost <= pc.Budget
                 AND ISNULL(pc.VarianceAgainstBudget, 0) >= 0
                THEN 1 ELSE 0
              END
        ) * 100.0
        / NULLIF(
            SUM(
                3
                + CASE
                    WHEN {_date_expr('pc.PlannedDeliveryDate')} IS NOT NULL
                     AND {_date_expr('pc.ActualDeliveryDate')} IS NOT NULL
                    THEN 1 ELSE 0
                  END
                + CASE
                    WHEN pc.ActualCost IS NOT NULL AND pc.ActualCost > 0 AND pc.Budget IS NOT NULL
                    THEN 1 ELSE 0
                  END
            ),
            0
        )
        AS decimal(10, 2)
    ) AS overall_quality_percent
FROM dbo.ProjectCost AS pc
INNER JOIN dbo.Project AS p
    ON p.ProjectID = pc.ProjectID
   AND p.IsDeleted = 0
   AND p.OrganizationID = {organization_id}
   AND {portfolio}
INNER JOIN dbo.InventorySupplier AS s
    ON s.SupplierID = pc.SupplierId
   AND s.IsDeleted = 0
LEFT JOIN dbo.[User] AS u
    ON u.UserID = p.ProjectManager
   AND u.IsDeleted = 0
WHERE pc.IsDeleted = 0
  AND pc.SupplierId IS NOT NULL
GROUP BY ISNULL(u.FullName, N'(no project manager)'), s.SupplierID, s.SupplierName
ORDER BY overall_quality_percent DESC,
         fully_compliant_line_count DESC,
         on_time_delivery_line_count DESC,
         on_budget_line_count DESC,
         project_manager_name,
         s.SupplierName"""


def compile_late_task_by_pm(
    plan: QueryPlan, metric: MetricDef, organization_id: int, settings: Settings
) -> str:
    portfolio = _scope_sql(settings, plan.scope)
    return f"""SELECT
    u.FullName AS project_manager_name,
    SUM(CASE WHEN trs.HasRAID = 0 THEN 1 ELSE 0 END) AS unexplained_delay_tasks_count,
    COUNT(trs.TaskID) AS total_overdue_tasks_count,
    CAST(
        SUM(CASE WHEN trs.HasRAID = 0 THEN 1 ELSE 0 END) * 100.0
        / NULLIF(COUNT(trs.TaskID), 0)
        AS decimal(18, 2)
    ) AS proportion_unexplained_delays_percent
FROM dbo.Project AS p
INNER JOIN dbo.[User] AS u
    ON u.UserID = p.ProjectManager
   AND u.IsDeleted = 0
   AND u.OrganisationID = {organization_id}
INNER JOIN (
    SELECT
        ot.TaskID,
        ot.ProjectID,
        CASE
            WHEN EXISTS (
                SELECT 1 FROM dbo.RaidRisk AS rr
                WHERE rr.TaskID = ot.TaskID AND rr.ProjectID = ot.ProjectID
                  AND rr.IsDeleted = 0 AND rr.Status = 1
            )
            OR EXISTS (
                SELECT 1 FROM dbo.RaidIssue AS ri
                WHERE ri.TaskID = ot.TaskID AND ri.ProjectID = ot.ProjectID
                  AND ri.IsDeleted = 0 AND ri.Status = 1
            )
            OR EXISTS (
                SELECT 1 FROM dbo.RaidDependency AS rd
                WHERE rd.TaskID = ot.TaskID AND rd.ProjectID = ot.ProjectID
                  AND rd.IsDeleted = 0 AND rd.Status = 1
            )
            THEN 1 ELSE 0
        END AS HasRAID
    FROM (
        SELECT t.TaskID, t.ProjectID
        FROM dbo.ProjectPhaseTask AS t
        WHERE t.IsDeleted = 0
          AND t.IsTaskCompleted = 0
          AND t.IsTaskStarted = 1
          AND t.Status NOT IN (2)
          AND (
                {_date_expr('t.StartDate')} IS NULL
                OR {_date_expr('t.StartDate')} <= CAST(GETDATE() AS date)
              )
          AND {_date_expr('t.EndDate')} IS NOT NULL
          AND {_date_expr('t.EndDate')} < CAST(GETDATE() AS date)
    ) AS ot
) AS trs ON trs.ProjectID = p.ProjectID
WHERE p.IsDeleted = 0
  AND p.OrganizationID = {organization_id}
  AND {portfolio}
GROUP BY u.FullName
HAVING COUNT(trs.TaskID) > 0
ORDER BY unexplained_delay_tasks_count DESC,
         proportion_unexplained_delays_percent DESC,
         project_manager_name"""


_REGISTRY: dict[str, CompilerFn] = {
    "supplier_late_deliveries": compile_supplier_late_deliveries,
    "qa_failure": compile_qa_failure,
    "true_profit": compile_true_profit,
    "cost_commitment": compile_cost_commitment,
    "quality_gate_delay": compile_quality_gate_delay,
    "supplier_quality_by_pm": compile_supplier_quality_by_pm,
    "late_task_by_pm": compile_late_task_by_pm,
}


class CompileError(ValueError):
    """Plan cannot be compiled from the semantic layer."""


def compile_query_plan(
    plan: QueryPlan,
    organization_id: int,
    settings: Settings,
    *,
    catalog: SemanticCatalog | None = None,
) -> str:
    """
    Compile a certified QueryPlan into T-SQL using semantic metric definitions.
    Raises CompileError if the plan is exploratory or the compiler_key is unknown.
    """
    if plan.certification != "certified" or not plan.metric:
        raise CompileError("Plan is not certified; use exploratory NL→SQL path.")

    catalog = catalog or get_semantic_catalog(settings)
    metric = catalog.get_metric(plan.metric)
    if metric is None:
        raise CompileError(f"Unknown metric: {plan.metric}")

    fn = _REGISTRY.get(metric.compiler_key)
    if fn is None:
        raise CompileError(f"No compiler registered for key: {metric.compiler_key}")

    sql = fn(plan, metric, organization_id, settings).strip()
    # Guardrails disallow trailing semicolons / comments — compiler emits clean SELECT.
    return sql


def registered_compiler_keys() -> frozenset[str]:
    return frozenset(_REGISTRY.keys())
