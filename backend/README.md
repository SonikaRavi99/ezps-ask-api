# EZPS governed NL-to-SQL (pilot)

**Not production-ready.** This is a **single-turn** question → SQL → table (+ optional summary) API, not a multi-turn chatbot.

Lab UI: `http://127.0.0.1:8000/ui/` · Ask: `POST /api/ask` · Tenant in lab: body `organization_id` (UK PLC is often `87`).

## How a question is answered

```
Question
  → Planner (QueryPlan)
  → Semantic resolver (certified vs exploratory — LLM cannot self-certify)
      ├ certified: YAML metric → deterministic T-SQL compiler
      └ exploratory: LangChain + Gemini/OpenAI NL→SQL (labelled exploratory)
  → Guardrails (SELECT-only, no UNION, OrganizationID check)
  → RolePermission table allowlist when AUTH_MODE=jwt
  → SQL Server → rows → optional summary
```

Certified formulas live in `backend/config/semantic/`. Golden SQL files in `golden_queries/` are **eval fixtures**, not the rule book.

## Certified metrics (7)

| Metric | Notes |
|--------|--------|
| `late_task_count` | Unexplained / late tasks by PM |
| `quality_gate_delay` | Live vs archive definitions differ |
| `supplier_late_deliveries` | ActualDeliveryDate > PlannedDeliveryDate |
| `qa_failure` | Spec / defect / quantity flags |
| `true_profit` | **Actual profit margin** (user screens): revenue − actual cost, default **by project**; also customer / PM. “Consistently profitable” stays exploratory. |
| `cost_commitment` | Live empty can be valid (`empty_live_ok`) |
| `supplier_quality_by_pm` | Same |

Empty **live** certified results must not be rewritten to archive.

## Setup

1. `backend/` venv, `pip install -r requirements.txt` (+ `requirements-dev.txt` for pytest).
2. ODBC Driver 18 for SQL Server.
3. Copy `.env.example` → `.env` (`MSSQL_*`, LLM key). Do not commit `.env`.
4. SQL Server must be reachable (`MSSQL_SERVER`). Allowlist your public IP if hosted in AWS.

```bash
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
pytest
# optional, needs DB:
EZPS_RUN_GOLDEN_DB=1 pytest -m integration
```

- `GET /health` — process up (not DB)
- `GET /db-smoke` — SQL Server
- `GET /api/config/client` — auth/RBAC/schema flags for the UI

## Schema

`SCHEMA_SOURCE=live` refreshes `INFORMATION_SCHEMA` into `schema_exports/live_tables_columns.csv` (TTL in `.env`). Exploratory NL→SQL slices that CSV.

## Auth and RBAC

| Mode | What happens |
|------|----------------|
| `AUTH_MODE=legacy` (lab) | Body `organization_id`. RolePermission RBAC is **not** applied (no EZPS user). |
| `AUTH_MODE=jwt` | Bearer from IdP (`JWT_JWKS_URL`, issuer, audience). Match email/UPN to `dbo.[User]`. Tenant + role from that row. `dbo.RolePermission` → tables via `config/permission_table_map.json`. |

`DEV_JWT_ENDPOINT` must stay off in production. Tenant isolation is still a **SQL predicate check**, not injection or RLS.

## Testing David’s questions

Use org **87**, one question at a time. Record `certification`, live vs archive, and whether the **table** answers the question (not a full-portfolio dump). Pareto / “why” / “likely next month” stay **exploratory**.

## Honest gaps

- No multi-turn follow-up (“filter that”, “why the top row”)
- No answer-level gold fixtures
- JWT needs IdP JWKS / issuer / audience
- No statement timeout / RLS

Pilot notes: `backend/validation_reports/VALIDATION_REPORT.md`
