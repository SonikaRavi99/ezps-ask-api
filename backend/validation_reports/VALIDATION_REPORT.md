# EZPS Semantic Layer — Validation Report

## 1. Validation date

**2026-08-30** (database execution completed against live `EzpsDbDevs`)

Prior report findings (false certification, exploratory repair of certified SQL, “consistently profitable” over-match) remain historical context and were **fixed** before this continuation.

Artefacts:

- `validation_phase_db.json` (certified E2E summary)
- this file

---

## 2. Architecture tested

```
User → Planner → QueryPlan → Deterministic Semantic Resolver
  → Certified: Semantic Layer → Deterministic Compiler
  → Exploratory: existing NL→SQL
  → Guardrails / RBAC → SQL Server → Result → Summary
```

No redesign. Small validation-only fixes this pass:

- synonym coverage for “late supplier deliveries” paraphrases (same metric)
- reject certification when question explicitly requests an **unsupported dimension** (e.g. true_profit “by project”)

---

## 3. Test environment

| Item | Value |
|------|--------|
| App config | `backend/.env` → `MSSQL_SERVER=localhost,1433`, `MSSQL_DATABASE=EzpsDbDevs`, `MSSQL_USER=sa`, ODBC Driver 18 |
| Same config for app + tests | **Yes** (`Settings()` / `app.db.connection_string`) |
| Port 1433 | **Listening** (this pass) |
| Database | `EzpsDbDevs` |
| Probe | `SELECT DB_NAME()` + live `Project` count (~521, `IsDeleted=0`) |
| Tenant used for certified E2E | Organization **87** |
| ODBC Driver 18 | **Installed** |
| pyodbc | Connected; certified queries executed |

### Connectivity diagnosis (historical vs this pass)

| Field | 2026-08-25 | 2026-08-30 |
|-------|------------|------------|
| Connection target | `localhost,1433` / `EzpsDbDevs` / `sa` / Encrypt=yes | same |
| Result | No TCP listener → ODBC login timeout | Connected; certified E2E **7/7 executed** |

---

## 4. Test counts (separated — do not merge)

### A. Unit / default pytest

**222 passed**, 65 deselected (integration), 0 failed  
(after this pass: re-run expects **≥224** with new validation cases)

### B. Structural SQL

Covered by golden guardrails + compiler `validate_sql_guardrails` on certified samples — **pass** in unit suite.

### C. Semantic / certification

`test_validation_phase.py` + `test_semantic_evaluation.py` — **pass** including:

- LLM cannot force certification
- ambiguous questions stay exploratory
- unsupported dimension in question → not certified
- empty_live_ok behaviour
- certified path does not exploratory-rewrite

### D. Database execution (certified semantic path)

**7 / 7** certified metrics executed against SQL Server (org 87).  
**11 / 11** compiled certified questions succeeded (including live + archive variants).  
**0** certified execution failures.

### E. Answer-level correctness

**0 / 0 verified**  
**Status: unavailable** — no trusted expected-result fixtures. Row counts and sample shapes below are **execution evidence**, not signed-off business answers.

### F. Golden SQL integration (`EZPS_RUN_GOLDEN_DB=1 pytest -m integration`)

**63 passed, 2 failed**, 226 unit tests deselected.

Failures are **exploratory golden files**, not certified compiler output:

| Golden | Error |
|--------|--------|
| `43_pm_ontime_phase_matched_last10_archive.sql` | Invalid column `vs_own_phase_history` |
| `55_pm_milestone_met_missed_rates.sql` | Aggregate on expression containing aggregate/subquery |

---

## 5. Certification audit

| Check | Result |
|-------|--------|
| LLM `certification` field trusted? | **No** |
| Metric name guess without synonym evidence? | **Rejected** |
| Unsupported dimension (e.g. true_profit by project)? | **Not certified** |
| Ambiguous “consistently profitable” / “most profitable” / predictive late / “financially healthy”? | **Exploratory** |
| Certified failure → exploratory repair keeping certified label? | **Prevented** |

---

## 6. Seven-metric audit

| Metric | Structural compile | DB execute (org 87) | Business status |
|--------|-------------------|---------------------|-----------------|
| late_task_count | PASS | PASS (4 rows, ~3.4s first run) | OK for controlled testing |
| quality_gate_delay | PASS | PASS (live 1 row; archive 1 row) | OK for controlled testing |
| supplier_late_deliveries | PASS | PASS (6 rows) | OK for controlled testing |
| qa_failure | PASS | PASS (20 rows) | OK for controlled testing |
| true_profit | PASS (explicit “true profit” wording) | PASS (customer 5 rows; PM 4 rows) | **BUSINESS CLARIFICATION REQUIRED** — formula ran; “consistently profitable” still exploratory |
| cost_commitment | PASS | PASS (live **0** rows; archive 16 rows) | OK; live empty is valid (`empty_live_ok`) |
| supplier_quality_by_pm | PASS | PASS (live **0** rows; archive 50 rows, at result cap) | OK; live empty is valid (`empty_live_ok`) |

---

## 7. Database connectivity status

**REACHABLE** — `localhost,1433` / `EzpsDbDevs` / org 87. See §3.

---

## 8. Database execution results

Full SQL and sample rows were captured during the 2026-08-30 E2E pass (lab org 87).

| Question (certified) | Metric | Scope | Rows | Exec s | Shape (columns) |
|----------------------|--------|-------|------|--------|-----------------|
| Unexplained delays by PM | late_task_count | live | 4 | 3.419 | PM, unexplained count, overdue count, % |
| QG delays by phase (live) | quality_gate_delay | live | 1 | 0.028 | PhaseName, count (Initiate=5) |
| QG delays by phase (archive) | quality_gate_delay | archive | 1 | 0.153 | PhaseName, count (Design=1) |
| Late supplier deliveries | supplier_late_deliveries | all | 6 | 0.024 | supplier, cost lines, late lines |
| Quality or cost problems | qa_failure | all | 20 | 0.011 | supplier, cost lines, QA fail lines |
| What is true profit? | true_profit | all | 5 | 0.022 | customer, counts, amount, % |
| True profit by PM | true_profit | all | 4 | 0.011 | PM, counts, amount, % |
| Cost commitment (live) | cost_commitment | live | **0** | 0.013 | empty — not rewritten to archive |
| Cost commitment (archive) | cost_commitment | archive | 16 | 0.014 | supplier + rates |
| Quality by PM (live) | supplier_quality_by_pm | live | **0** | 0.019 | empty — not rewritten to archive |
| Quality by PM (archive) | supplier_quality_by_pm | archive | 50 | 0.020 | PM × supplier KPIs (capped) |

All compiled SQL passed `validate_sql_guardrails` before execute. First `late_task_count` run is slower (task/RAID subquery); subsequent certified queries were tens of milliseconds.

Ambiguous questions stayed **exploratory** (not executed on the certified path): consistently profitable, most profitable, likely late next month, Project X losing money, financially healthy. “Show true profit by project” → exploratory (unsupported dimension).

---

## 9. Answer-level validation results

**Unavailable.** Executing SQL and getting rows is not the same as verifying the numbers against a signed-off expected result set. Do not treat §8 samples as gold.

---

## 10. Empty-result validation

| Check | Result |
|-------|--------|
| Unit: empty_live_ok only when live | PASS |
| Unit: certified empty does not force exploratory | PASS |
| Live DB case with zero live / non-zero archive | **PASS** — `cost_commitment` live 0 / archive 16; `supplier_quality_by_pm` live 0 / archive 50; certified empty **not** repaired to archive or exploratory |

---

## 11. Tenant-security validation

| Mechanism | Present? |
|-----------|----------|
| A. Deterministic injection | **No** |
| B. Validation / check (AST must contain org literal) | **Yes** |
| C. SQL Server RLS | **No** |
| D. Other | Optional JWT + `ASK_ALLOWED_ORGANIZATION_IDS` allowlist |

Wrong-org literal fails guardrails in unit tests.  
Live compile: org **87** SQL contains `OrganizationID = 87` (true_profit: 5 rows); org **1** SQL contains `OrganizationID = 1` (0 rows). Predicate is compiled, not injected at the driver.

**Current implementation is NOT production-grade tenant isolation.**

---

## 12. Golden evaluation

Classification (intent comment as question; non-DB):

| Class | Count (approx) |
|-------|----------------|
| Certified semantic routing | 14 |
| Exploratory | 47 |
| Business clarification (`true_profit`-linked intents that do not certify) | 3 (27, 47, 62) |
| Obsolete / unsupported (inspect script) | 1 (`11_`) |

SQL text need not match goldens; semantic/structural comparison only where certified.

Answer-level vs golden results: **unavailable**.

Golden file execute-on-DB: **63/65** ran; **2** goldens fail on live SQL Server (see §4.F). Those files are eval fixtures, not certified compiler output.

---

## 13. true_profit business clarification

### Current semantic definition

`true_profit_amount = RevenueExVAT − SUM(ProjectCost.ActualCost)` where `ActualCost IS NOT NULL AND ActualCost > 0`, plus percent. Planned profit (`Revenue − ProjectBudgetExVAT`) is forecast only.  
Certified synonyms require explicit “true profit” / revenue−actual wording — **not** “consistently profitable”.

### What goldens appear to require

| Golden | Appears to require |
|--------|-------------------|
| 62 | Intent: “consistently deliver profitable projects”; SQL uses ActualCost true margin |
| 47 | “Increasingly profitable” / measurable spend (`ActulBudgetSpend`) MoM |
| 27 | Live planned profitability variance |

### Exact conflict

English “consistently / increasingly / most profitable” ≠ a single defined EZPS aggregation.  
SQL in 62 aligns with semantic **formula**, but **Intent wording** must not auto-certify without product definition of “consistently”.

### Decision required from EZPS / business owner

1. Is “consistently profitable” the same as `true_profit` (and if so, what consistency rule: count of profitable projects, threshold, time window)?  
2. Should ActulBudgetSpend MoM be a **separate** future certified metric (not `true_profit`)?  
3. Should golden 62’s Intent comment be rewritten to “true profit …”?

Until then: **do not** claim full business certification for ambiguous profitable language. Explicit “true profit” compiles and executes; that does not close the product question on “consistently”.

---

## 14. Known production gaps

1. Answer-level fixtures (row-level expected results)  
2. Resolve true_profit clarification (consistently / increasingly / most profitable)  
3. Tenant injection or RLS (check-only is not enough)  
4. Real IdP; disable DEV_JWT  
5. INFORMATION_SCHEMA live refresh  
6. Timeouts / quotas / observability / archive scan protection  
7. Repair or retire failing goldens 43 and 55 (exploratory eval only)  
8. Do not expand certified pack until (2) is answered  

Certified SQL is fast after first late-task query; production still needs statement timeout / row caps.

---

## 15. Final verdict

# READY FOR CONTROLLED TESTING

Not production-ready.

Certified path (planner → resolver → compiler → guardrails → SQL Server) executed **all 7 metrics** on `EzpsDbDevs` org 87 with **0 execution failures**. Live empty results for cost commitment and supplier quality by PM were returned as empty (`empty_live_ok`), not rewritten. Ambiguous profit / forecast questions stayed exploratory.

Still blocking production: no answer-level fixtures, `true_profit` business clarification, check-only tenant isolation, no RLS, two failing golden SQL files, no live schema refresh.
