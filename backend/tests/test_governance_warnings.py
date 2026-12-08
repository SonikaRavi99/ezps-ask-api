"""Heuristic warnings for governance-style questions."""

from __future__ import annotations

from app.governance_warnings import warnings_for_ask


def test_warns_risk_issue_without_raidissue() -> None:
    q = "Which PMs have the lowest rate of risk → issue conversion?"
    sql = "SELECT 1 AS x FROM dbo.Project AS p WHERE p.OrganizationID = 87"
    w = warnings_for_ask(q, sql)
    assert len(w) == 1
    assert "RaidIssue" in w[0]


def test_no_warn_when_raidissue_present() -> None:
    q = "Risk to issue conversion by PM"
    sql = "SELECT * FROM dbo.RaidIssue AS i INNER JOIN dbo.Project AS p ON p.ProjectID = i.ProjectID WHERE p.OrganizationID = 87"
    assert warnings_for_ask(q, sql) == []


def test_warns_contractual_milestone_without_revenue() -> None:
    q = "List contractual milestones at risk"
    sql = "SELECT m.MilestoneName FROM dbo.ProjectMilestones AS m JOIN dbo.Project AS p ON p.ProjectID=m.ProjectID WHERE p.OrganizationID=87"
    w = warnings_for_ask(q, sql)
    assert len(w) == 1
    assert "RevenueValue" in w[0]


def test_warns_milestone_type_without_lookup_table() -> None:
    q = "Which milestone types account for most missed milestones?"
    sql = (
        "SELECT m.ProjectMilestoneTypeId, COUNT(*) AS c FROM dbo.ProjectMilestones AS m "
        "JOIN dbo.Project AS p ON p.ProjectID = m.ProjectID WHERE p.OrganizationID = 87 GROUP BY m.ProjectMilestoneTypeId"
    )
    w = warnings_for_ask(q, sql)
    assert any("ProjectMilestoneType" in x for x in w)


def test_warns_supplier_question_without_projectcost() -> None:
    q = "Which suppliers account for the majority of cost overruns?"
    sql = (
        "SELECT s.SupplierName FROM dbo.Project AS p "
        "LEFT JOIN dbo.InventorySupplier AS s ON s.SupplierID = p.SupplierID WHERE p.OrganizationID = 87"
    )
    w = warnings_for_ask(q, sql)
    assert any("ProjectCost" in x for x in w)


def test_warns_milestone_success_via_customer_acceptance() -> None:
    q = "Which business units achieve the highest rate of milestone success?"
    sql = (
        "SELECT COUNT(CASE WHEN m.IsCustomerAccepted = 1 THEN 1 END) FROM dbo.ProjectMilestones AS m "
        "JOIN dbo.Project AS p ON p.ProjectID = m.ProjectID WHERE p.OrganizationID = 87"
    )
    w = warnings_for_ask(q, sql)
    assert any("customer-acceptance" in x.lower() or "met vs missed" in x for x in w)


def test_warns_milestone_type_filtered_by_tenant_org() -> None:
    q = "List all milestone types in the system"
    sql = (
        "SELECT mt.Id, mt.Name FROM dbo.ProjectMilestoneType AS mt "
        "WHERE mt.IsDeleted = 0 AND mt.OrganisationId = 87"
    )
    w = warnings_for_ask(q, sql)
    assert any("shared catalog" in x.lower() for x in w)


def test_warns_supplier_orgnizationid_tenant_filter() -> None:
    q = "Which suppliers show increasing delivery delays over time?"
    sql = (
        "SELECT s.SupplierName FROM dbo.ProjectCost AS pc "
        "JOIN dbo.Project AS p ON p.ProjectID = pc.ProjectID AND p.OrganizationID = 87 "
        "JOIN dbo.InventorySupplier AS s ON s.SupplierID = pc.SupplierId "
        "AND s.OrgnizationID = 87 WHERE pc.IsDeleted = 0"
    )
    w = warnings_for_ask(q, sql)
    assert any("shared catalog" in x.lower() and "SupplierID" in x for x in w)


def test_warns_unexplained_delays_proportion_order_before_count() -> None:
    q = "Which project managers generate the highest proportion of unexplained delays?"
    sql = (
        "SELECT u.FullName, SUM(CASE WHEN HasRAID = 0 THEN 1 ELSE 0 END) AS late_tasks_with_no_raid, "
        "COUNT(*) AS total_late_tasks, "
        "CAST(SUM(CASE WHEN HasRAID = 0 THEN 1 ELSE 0 END) * 100.0 / COUNT(*) AS decimal(18,2)) "
        "AS proportion_unexplained_delays_percent "
        "FROM dbo.Project AS p GROUP BY u.FullName "
        "ORDER BY proportion_unexplained_delays_percent DESC, late_tasks_with_no_raid DESC"
    )
    w = warnings_for_ask(q, sql)
    assert any("ORDER BY" in x and "proportion" in x.lower() for x in w)


def test_no_warn_unexplained_delays_count_order_first() -> None:
    q = "Which project managers have the most unexplained delays?"
    sql = (
        "SELECT u.FullName, SUM(CASE WHEN HasRAID = 0 THEN 1 ELSE 0 END) AS unexplained_delay_tasks_count, "
        "CAST(SUM(CASE WHEN HasRAID = 0 THEN 1 ELSE 0 END) * 100.0 / COUNT(*) AS decimal(18,2)) "
        "AS proportion_unexplained_delays_percent "
        "FROM dbo.Project AS p GROUP BY u.FullName "
        "ORDER BY unexplained_delay_tasks_count DESC, proportion_unexplained_delays_percent DESC"
    )
    w = warnings_for_ask(q, sql)
    assert not any("ORDER BY" in x for x in w)


def test_warns_unexplained_delays_missing_count_column() -> None:
    q = "Which PMs have unexplained delays on late tasks?"
    sql = (
        "SELECT u.FullName, "
        "CAST(SUM(CASE WHEN HasRAID = 0 THEN 1 ELSE 0 END) * 100.0 / COUNT(*) AS decimal(18,2)) "
        "AS proportion_unexplained_delays_percent "
        "FROM dbo.Project AS p GROUP BY u.FullName "
        "ORDER BY proportion_unexplained_delays_percent DESC"
    )
    w = warnings_for_ask(q, sql)
    assert any("count column" in x.lower() for x in w)


def test_warns_archive_qg_delay_past_planned_only() -> None:
    q = "Which project phases generate the highest number of quality gate delays in closed projects?"
    sql = (
        "SELECT ph.PhaseName, COUNT(*) AS quality_gate_delay_count "
        "FROM dbo.Project AS p "
        "INNER JOIN dbo.ProjectPhase AS ph ON ph.ProjectID = p.ProjectID "
        "WHERE p.IsDeleted = 0 AND p.OrganizationID = 87 AND p.IsArchived = 1 "
        "AND TRY_CONVERT(date, ph.QGFinishDate, 104) < CAST(GETDATE() AS date) "
        "GROUP BY ph.PhaseName ORDER BY quality_gate_delay_count DESC"
    )
    w = warnings_for_ask(q, sql)
    assert any("archived" in x.lower() and "ActualFinishDate" in x for x in w)


def test_no_warn_archive_qg_delay_actual_vs_planned() -> None:
    q = "Which project phases generate the highest number of quality gate delays in closed projects?"
    sql = (
        "SELECT PhaseName, COUNT(*) AS quality_gate_delay_count FROM ("
        "SELECT ph.PhaseName, "
        "TRY_CONVERT(date, ph.QGFinishDate, 104) AS planned_qg_finish, "
        "TRY_CONVERT(date, t.ActualFinishDate, 104) AS actual_qg_close "
        "FROM dbo.Project AS p "
        "JOIN dbo.ProjectPhase AS ph ON ph.ProjectID = p.ProjectID "
        "JOIN dbo.ProjectPhaseTask AS t ON t.PhaseID = ph.PhaseID "
        "WHERE p.IsArchived = 1 AND t.TaskName LIKE N'%Quality Gate%' "
        ") x WHERE actual_qg_close > planned_qg_finish "
        "GROUP BY PhaseName ORDER BY quality_gate_delay_count DESC"
    )
    w = warnings_for_ask(q, sql)
    assert not any("archived" in x.lower() and "GETDATE" in x for x in w)


def test_warns_least_qg_delay_without_zero_fill() -> None:
    q = "Which project phases generate the least number of quality gate delays?"
    sql = (
        "SELECT ph.PhaseName, COUNT(*) AS quality_gate_delay_count "
        "FROM dbo.Project AS p JOIN dbo.ProjectPhase AS ph ON ph.ProjectID = p.ProjectID "
        "WHERE (p.IsArchived = 0 OR p.IsArchived IS NULL) "
        "AND TRY_CONVERT(date, ph.QGFinishDate, 104) < CAST(GETDATE() AS date) "
        "GROUP BY ph.PhaseName ORDER BY quality_gate_delay_count ASC"
    )
    w = warnings_for_ask(q, sql)
    assert any("zero-fill" in x.lower() for x in w)


def test_warns_pm_ontime_trend_without_phase_match() -> None:
    q = "Which project managers show improving on-time task completion trends?"
    sql = (
        "SELECT u.FullName AS project_manager_name, "
        "SUM(CASE WHEN actual_finish <= planned_end THEN 1 ELSE 0 END) AS current_period_on_time_tasks, "
        "COUNT(*) AS current_period_total_tasks "
        "FROM dbo.Project AS p JOIN dbo.[User] AS u ON u.UserID = p.ProjectManager "
        "GROUP BY u.FullName"
    )
    w = warnings_for_ask(q, sql)
    assert any("phase-matched" in x.lower() for x in w)


def test_no_warn_pm_ontime_trend_with_phase_history() -> None:
    q = "Which project managers show improving on-time task completion trends?"
    sql = (
        "SELECT u.FullName AS project_manager_name, "
        "f.PhaseName AS current_live_phase, "
        "h.hist_on_time_tasks, l.live_on_time AS current_phase_on_time_rate, "
        "CASE WHEN 1=1 THEN N'Above history' END AS vs_own_phase_history "
        "FROM dbo.Project AS p "
        "JOIN dbo.ProjectPhase AS ph ON ph.ProjectID = p.ProjectID "
        "JOIN dbo.ProjectPhaseTask AS t ON t.PhaseID = ph.PhaseID "
        "WHERE p.IsArchived = 1 AND t.ActualFinishDate IS NOT NULL"
    )
    w = warnings_for_ask(q, sql)
    assert not any("phase-matched" in x.lower() for x in w)


def test_warns_supplier_delivery_via_project_completion_dates() -> None:
    q = "Which suppliers show increasing delivery delays over time?"
    sql = (
        "SELECT s.SupplierName FROM dbo.Project AS p "
        "JOIN dbo.InventorySupplier AS s ON s.SupplierID = p.SupplierID "
        "WHERE p.ActualCompletiondDate > p.ExpectedCompletionDate AND p.OrganizationID = 87"
    )
    w = warnings_for_ask(q, sql)
    assert any("PlannedDeliveryDate" in x or "ProjectCost" in x for x in w)


def test_warns_increasing_defects_without_lag() -> None:
    q = "Which suppliers show increasing defect rates over time?"
    sql = (
        "SELECT s.SupplierName, SUM(CASE WHEN pc.IsDefectFree = 0 THEN 1 ELSE 0 END) AS c "
        "FROM dbo.ProjectCost AS pc JOIN dbo.Project AS p ON p.ProjectID = pc.ProjectID "
        "JOIN dbo.InventorySupplier AS s ON s.SupplierID = pc.SupplierId "
        "WHERE p.OrganizationID = 87 GROUP BY s.SupplierName"
    )
    w = warnings_for_ask(q, sql)
    assert any("LAG" in x for x in w)


def test_warns_profitability_variance_without_actual_cost() -> None:
    q = "Which project types generate the majority of project profitability variance?"
    sql = (
        "SELECT p.ProjectTypeID, SUM(p.RevenueExVAT - p.ProjectBudgetExVAT) "
        "AS total_profitability_variance_magnitude "
        "FROM dbo.Project AS p WHERE p.OrganizationID = 87 GROUP BY p.ProjectTypeID"
    )
    w = warnings_for_ask(q, sql)
    assert any("ProjectCost" in x or "ActualCost" in x or "planned profit" in x.lower() for x in w)


def test_warns_change_request_without_cr_table() -> None:
    q = "Of the open or live projects, which customers present the highest probability of project change requests?"
    sql = (
        "SELECT c.CustomerName, COUNT(*) AS change_plan_count "
        "FROM dbo.ChangePlan AS cp JOIN dbo.Customer AS c ON 1=1 "
        "JOIN dbo.Project AS p ON p.OrganizationID = 87 GROUP BY c.CustomerName"
    )
    w = warnings_for_ask(q, sql)
    assert any("dbo.CR" in x for x in w)


def test_no_warn_change_request_with_cr_table() -> None:
    q = "Which customers have the highest number of project change requests?"
    sql = (
        "SELECT c.CustomerName, COUNT(*) AS cr_count FROM dbo.CR AS cr "
        "JOIN dbo.Project AS p ON p.ProjectID = cr.ProjectId "
        "JOIN dbo.Customer AS c ON c.CustomerID = p.CustomerID "
        "WHERE p.OrganizationID = 87 GROUP BY c.CustomerName"
    )
    w = warnings_for_ask(q, sql)
    assert not any("dbo.CR" in x and "Do not use ChangePlan" in x for x in w)


def test_warns_missed_milestone_using_customer_accepted() -> None:
    q = "Which live projects have missed milestones?"
    sql = (
        "SELECT m.MilestoneName FROM dbo.ProjectMilestones AS m "
        "JOIN dbo.Project AS p ON p.ProjectID = m.ProjectID "
        "WHERE p.OrganizationID = 87 AND m.IsCustomerAccepted = 0"
    )
    w = warnings_for_ask(q, sql)
    assert any("ActualFinishDate" in x or "open" in x.lower() for x in w)


def test_warns_profitability_without_actual_spend() -> None:
    q = "Which customers have projects that are becoming increasingly profitable?"
    sql = (
        "SELECT c.CustomerName, p.RevenueExVAT - p.ProjectBudgetExVAT AS planned_margin "
        "FROM dbo.Project AS p JOIN dbo.Customer AS c ON c.CustomerID = p.CustomerID "
        "WHERE p.OrganizationID = 87 AND (p.IsArchived = 0 OR p.IsArchived IS NULL)"
    )
    w = warnings_for_ask(q, sql)
    assert any("ActulBudgetSpend" in x or "ProjectCost" in x or "planned profit" in x.lower() for x in w)


def test_warns_consistently_profitable_without_projectcost() -> None:
    q = "Which customers consistently deliver profitable projects?"
    sql = (
        "SELECT c.CustomerName, COUNT(*) AS profitable_project_count, "
        "SUM(p.RevenueExVAT - p.ProjectBudgetExVAT) AS total_profit_from_projects "
        "FROM dbo.Project AS p JOIN dbo.Customer AS c ON c.CustomerID = p.CustomerID "
        "WHERE p.OrganizationID = 87 GROUP BY c.CustomerName"
    )
    w = warnings_for_ask(q, sql)
    assert any("ProjectCost" in x or "ActualCost" in x for x in w)


def test_warns_variance_against_budget_positive_as_overrun() -> None:
    q = "Which suppliers account for the majority of cost overruns?"
    sql = (
        "SELECT s.SupplierName, SUM(CASE WHEN pc.VarianceAgainstBudget > 0 "
        "THEN pc.VarianceAgainstBudget ELSE 0 END) AS overrun "
        "FROM dbo.ProjectCost AS pc JOIN dbo.Project AS p ON p.ProjectID = pc.ProjectID "
        "JOIN dbo.InventorySupplier AS s ON s.SupplierID = pc.SupplierId "
        "WHERE p.OrganizationID = 87 GROUP BY s.SupplierName"
    )
    w = warnings_for_ask(q, sql)
    assert any("NEGATIVE" in x for x in w)


def test_warns_task_type_risks_without_taskname() -> None:
    q = "Which task types generate the highest number of risks?"
    sql = (
        "SELECT t.TaskType, COUNT(*) AS c FROM dbo.RaidRisk AS r "
        "JOIN dbo.ProjectPhaseTask AS t ON t.TaskID = r.TaskID GROUP BY t.TaskType"
    )
    w = warnings_for_ask(q, sql)
    assert any("TaskName" in x for x in w)


def test_warns_phase_predictable_without_completed_ontime() -> None:
    q = "Which project phases are most predictable across all projects?"
    sql = (
        "SELECT ph.PhaseName, COUNT(*) AS overdue FROM dbo.ProjectPhase AS ph "
        "JOIN dbo.ProjectPhaseTask AS t ON t.PhaseID = ph.PhaseID "
        "WHERE t.EndDate < GETDATE() GROUP BY ph.PhaseName"
    )
    w = warnings_for_ask(q, sql)
    assert any("COMPLETED" in x or "completed" in x for x in w)


def test_warns_phase_predictable_without_raid() -> None:
    q = "Which project phases are most predictable across all projects?"
    sql = (
        "SELECT ph.PhaseName, COUNT(*) AS completed_tasks_in_phase "
        "FROM dbo.Project AS p "
        "JOIN dbo.ProjectPhase AS ph ON ph.ProjectID = p.ProjectID "
        "JOIN dbo.ProjectPhaseTask AS t ON t.PhaseID = ph.PhaseID "
        "WHERE t.IsTaskCompleted = 1 AND t.ActualFinishDate IS NOT NULL "
        "GROUP BY ph.PhaseName"
    )
    w = warnings_for_ask(q, sql)
    assert any("RAID" in x for x in w)


def test_warns_supplier_quality_by_pm_live_without_isarchived() -> None:
    q = (
        "In live projects, based on the quality delivery performance measurements, "
        "which suppliers perform best by Project manager?"
    )
    sql = (
        "SELECT u.FullName AS project_manager_name, s.SupplierName, COUNT(*) AS total_cost_line_count, "
        "SUM(CASE WHEN pc.IsSpecificationMet = 1 AND pc.IsDefectFree = 1 AND pc.IsQuantityMet = 1 "
        "THEN 1 ELSE 0 END) AS fully_compliant_line_count "
        "FROM dbo.ProjectCost AS pc "
        "JOIN dbo.Project AS p ON p.ProjectID = pc.ProjectID "
        "JOIN dbo.InventorySupplier AS s ON s.SupplierID = pc.SupplierId "
        "JOIN dbo.[User] AS u ON u.UserID = p.ProjectManager "
        "WHERE p.OrganizationID = 87 GROUP BY u.FullName, s.SupplierName"
    )
    w = warnings_for_ask(q, sql)
    assert any("IsArchived" in x for x in w)
    assert any("on-time" in x.lower() or "PlannedDeliveryDate" in x or "VarianceAgainstBudget" in x for x in w)


def test_warns_supplier_quality_by_pm_without_projectcost() -> None:
    q = (
        "With all Archived projects, based on the quality delivery performance measurements "
        "which suppliers perform best by Project manager?"
    )
    sql = (
        "SELECT u.FullName AS project_manager_name, s.SupplierName, COUNT(*) AS c "
        "FROM dbo.Project AS p "
        "JOIN dbo.InventorySupplier AS s ON s.SupplierID = p.SupplierID "
        "JOIN dbo.[User] AS u ON u.UserID = p.ProjectManager "
        "WHERE p.IsArchived = 1 AND p.OrganizationID = 87 GROUP BY u.FullName, s.SupplierName"
    )
    w = warnings_for_ask(q, sql)
    assert any("ProjectCost" in x for x in w)


def test_warns_project_type_delays_without_project_name() -> None:
    q = "Which project types generate the most delivery delays?"
    sql = (
        "SELECT p.ProjectTypeID, COUNT(*) AS total_delivery_delays "
        "FROM dbo.Project AS p GROUP BY p.ProjectTypeID"
    )
    w = warnings_for_ask(q, sql)
    assert any("ProjectName" in x for x in w)
