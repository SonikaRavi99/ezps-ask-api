# EZPS Ask API — knowledge transfer

Audience: EZPS technical lead  
Status: lab pilot, ready to discuss injection into Devs  
Owner of this work: Sonika  
Code: `backend/` in this repo

This note covers what is built, how it is meant to sit next to the existing EZPS application, and what is still planned. It is a handover, not a production sign-off.

---

## 1. What this is

EZPS already stores projects, tasks, costs, milestones, RAID, and roles in SQL Server. People such as David ask business questions in English (“actual profit margin by project”, “which suppliers are late”).

This work is a **Python API** that:

1. Takes one question.
2. Turns it into **one read-only SELECT**.
3. Checks that SQL before it runs.
4. Returns rows plus a **short spoken answer**.

It does **not** replace the EZPS application. The intended join is a **sidecar**: the existing app keeps login and screens; a chat/Ask control calls this API.

Lab UI (for testing only): `http://127.0.0.1:8000/ui/`  
Main contract: `POST /api/ask`

---

## 2. How a question is answered

```
Question
  → Planner (what metric, live or archive, by project / customer / PM)
  → Resolver (certified or exploratory — the model cannot certify itself)
       certified:    YAML definition → fixed T-SQL compiler (no LLM for the formula)
       exploratory:  Gemini or OpenAI writes SQL, using a schema slice
  → Guardrails (SELECT only, no UNION, OrganisationID must match this caller)
  → RolePermission table allowlist (only when JWT auth is on)
  → SQL Server
  → Short answer (table stays available as evidence)
```

Two paths exist on purpose.

| Path | When | Why |
|---|---|---|
| Certified | A known metric (profit, late deliveries, quality gates, …) | The formula must stay stable. David’s screen wording maps to YAML, not to a new prompt each time. |
| Exploratory | Everything else (Pareto, “why”, probability, long-tail BI) | Users still get an answer. The response is checked, and it is not labelled as a locked metric. |

Gold SQL files in `golden_queries/` are **tests**. They are not stuffed into the prompt as the rule book.

---

## 3. How this joins the existing application

Recommended shape:

```
Existing EZPS UI
  → same user JWT
  → POST /api/ask  { "question": "..." }
  → this FastAPI service
  → same SQL Server (read-only login)
```

What the API does with the token (already coded, not switched on in the lab):

1. Verify the JWT (JWKS, issuer, audience).
2. Read email or username from the token.
3. Match `dbo.[User]` on Email1, Email2, or Username.
4. Take **organisation and role from that row**, not from the browser.
5. Load `dbo.RolePermission` for that role and org.
6. Map screen permissions (for example `Permissions.ProjectCost.View`) to SQL tables via `backend/config/permission_table_map.json`.
7. Reject SQL that touches tables outside that allowlist.

Lab today still uses `AUTH_MODE=legacy`: the tester sends `organization_id` in the JSON body (UK PLC is **87**). That is fine for a lab. It must not ship. Anyone who can call the API could claim another organisation.

Tenant isolation in SQL is a **predicate check**: generated SQL must contain `OrganizationID` / `OrganisationID` equal to the caller’s org, usually on `dbo.Project`. Shared catalogues (milestone types, suppliers) are joined through the project. Filtering those catalogues by the project tenant often returns zero rows. That was a real bug and is documented in the governance hint.

---

## 4. What is already built

### API

| Endpoint | Role |
|---|---|
| `POST /api/ask` | Question → SQL → rows → optional short summary |
| `POST /api/summarize` | Summary of the last result |
| `POST /api/auth/resolve-employee` | Look up user / org / role (lab helper) |
| `GET /health` | Process is up (does not prove the database) |
| `GET /db-smoke` | Can we log in to SQL Server? |
| `GET /api/config/client` | Flags the test UI uses (JWT on/off, RBAC, schema) |
| `GET /docs` | Swagger |
| `GET /ui/` | Lab page. Not the product UI. |

### Certified metrics (7)

Defined in `backend/config/semantic/metrics/`.

| Metric | Meaning |
|---|---|
| `true_profit` | Actual profit margin: RevenueExVAT minus ProjectCost ActualCost. Default grain is **by project**. Also customer and project manager. “Consistently profitable” stays exploratory. |
| `supplier_late_deliveries` | ProjectCost ActualDeliveryDate after PlannedDeliveryDate |
| `cost_commitment` | Cost commitment on lines that have real actuals. Empty live can be a valid answer. |
| `qa_failure` | Spec / defect / quantity flags on ProjectCost |
| `quality_gate_delay` | Live and archive use different definitions. “Least” returns all six phases, including zeros. |
| `late_task_count` | Unexplained late tasks by project manager (late, no open RAID on the task) |
| `supplier_quality_by_pm` | Supplier quality grouped by project manager |

Empty **live** certified results are not rewritten into the archive. Pre-Build projects often have no cost lines. That empty result is correct.

### Safety and resilience

- Parser (`app/guardrails.py`, sqlglot): one SELECT, no extra statements, no INSERT/UPDATE/DELETE/UNION, tenant id must appear in the SQL.
- Exploratory repair loop: up to 3 attempts if guardrails, SQL Server, or governance checks fail. Certified SQL is never rewritten by the model.
- Schema retrieval: exploratory prompts get pinned core tables plus question-relevant tables, capped (~50 tables, ~28k characters). The full warehouse is not sent.
- Live schema cache from `INFORMATION_SCHEMA`. If refresh fails, the last CSV is used.
- Result cap (`max_result_rows`, default 500). ODBC connect timeout 30 seconds.
- LLM errors become HTTP 401 / 429 / 502 / 503 with a readable message.
- Audit: one JSON line per ask in `backend/logs/audit.jsonl` (question preview, org, duration, ok/error, attempts). Full SQL is off unless `AUDIT_LOG_INCLUDE_SQL=true`.

### Reply style (David, Nov 2026)

Default summary is short: name and number, then one follow-up offer. The evidence table is hidden in the lab UI until **Show data table**. The automatic line “Exploratory answer (not a certified EZPS metric)” was removed from every summary. Certification is still in the JSON (`certification`, `execution_path`, `interpreted_metric`).

### Business rules already encoded

These came from David’s reviews and live testing on org 87. They live in `backend/config/governance_test_scope_hint.txt`, `app/governance_prompt.py`, `app/governance_warnings.py`, and `app/summarize.py`.

- Customer commit date is `ExpectedCompletionDate`. On-time vs the customer compares **predicted** completion to that date, not only to the internal planned date.
- Milestones are met or missed from **task actual finish vs milestone date**. `IsCustomerAccepted` is not the missed flag. Later-phase tasks that have not started mean the milestone is still **open**.
- Milestone **type** is `ProjectMilestoneType.Name` (Contractual Payment, Customer Satisfaction, Project Progress, Regulatory Approval, Certification, Other). Raw type id or milestone name is the wrong grain.
- Project milestone types are often a shared catalogue. Do not filter `ProjectMilestoneType.OrganisationId` to the project tenant.
- Supplier performance is `ProjectCost`, not `Project.SupplierID` alone. Supplier org column is a shared catalogue (and the column is spelled `OrgnizationID`).
- Risk scores are Likelihood × Impact on the scale 1, 3, 5. Valid scores are 1, 3, 9, 15, 25. Maximum is 25.
- Change requests are `dbo.CR` and `dbo.CRDetail` (project id → project → customer). `ChangePlan` is a different table.
- Profit variance uses actual cost. Summing planned revenue minus budget across all live projects is not variance.
- Pareto: if the top slice is not about 80% of the impact, the answer should say the 80/20 split is not met.
- Quality-gate “least” must include phases with zero delays.

### Data used in the lab

- Database: `EzpsDbDevs`
- Server (current): `18.132.201.16,29247`
- Test organisation: **87** (UK PLC)
- Access is an AWS security-group allowlist of the developer’s public IP. Moving networks requires a new allowlist.
- SQL login has failed before with error **18456** for user `developer` (password rotated or login disabled). That is a credentials issue, not a bug in the question SQL.

Do not commit `.env`. It holds the SQL password and the LLM key.

---

## 5. Repository map

| Path | What it is |
|---|---|
| `backend/app/main.py` | HTTP API and the ask loop |
| `backend/app/pipeline.py` | Certified vs exploratory |
| `backend/app/planner/` | Question → structured plan |
| `backend/app/semantic/` | Metric catalog and the rule that only the resolver may certify |
| `backend/app/compiler/` | YAML metric → T-SQL |
| `backend/config/semantic/` | Metric, entity, and relationship YAML |
| `backend/app/nl2sql.py` | Exploratory SQL generation and repair prompt |
| `backend/app/context_loader.py` | Schema slice and golden-example selection |
| `backend/app/guardrails.py` | SELECT-only and tenant check |
| `backend/app/auth.py` | JWT verify and user → org/role |
| `backend/app/permission_rbac.py` | `RolePermission` query |
| `backend/config/permission_table_map.json` | Screen permission → tables |
| `backend/app/governance_prompt.py` | Rules sent to the model |
| `backend/config/governance_test_scope_hint.txt` | Longer EZPS rules (David) |
| `backend/app/governance_warnings.py` | After SQL is written, flag known mistakes and ask for a repair |
| `backend/app/summarize.py` | Short spoken answer |
| `backend/app/db.py` | pyodbc |
| `backend/app/schema_live.py` | Refresh column list from the live database |
| `backend/app/audit.py` | JSONL audit |
| `backend/static/test_ui/index.html` | Lab page |
| `backend/logs/audit.jsonl` | Ask history |
| `golden_queries/` | Eval SQL, not the product brain |
| `documents/` | David’s question packs and this note |
| `schema_exports/live_tables_columns.csv` | Cached schema (~219 tables) |

Run:

```bash
cd backend
# venv + pip install -r requirements.txt
# copy .env.example to .env and fill MSSQL_* and the LLM key
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
pytest
```

Needs **ODBC Driver 18 for SQL Server**. `GET /db-smoke` is the first check after an IP or password change.

---

## 6. What David has already accepted

His written review (through most of the second Q&A pack) says the model is generally good. Many answers were “correct at the time of the query”. Several weak answers were his question being too open (live vs archive, or “this project” with no name).

He also sent a 4-page **interactions framework** (2 Nov 2026):

- Answer in one or two sentences.
- Offer one follow-up.
- Show a table only when they ask to compare, rank, or see the data.
- Keep follow-up context (“the next project manager”, “why?”).
- Do not repeat “not a certified metric” on every answer.
- If 80/20 is not true, say so.
- Analyse deeply. Answer simply.

The short-answer behaviour and hidden table are in the lab UI. **Conversation memory is not.** Each ask is still one turn. “Why?” does not know the previous project unless the user names it.

A Q&A document was sent to David. He started a review (about page 66 of 88) and planned to finish it. Feedback in batches of about 20 questions is the working agreement, because the lab LLM quota is small.

---

## 7. What is planned

### To inject into Devs (next real milestone)

1. **JWT on.** `AUTH_MODE=jwt`. Need from EZPS: JWKS URL, issuer, audience, and which claim holds email or username (email, preferred_username, or upn). Match that to `dbo.[User]`.
2. **Read-only SQL login.** The app login should not be able to write. Guardrails are the first lock; the login is the second.
3. **IP / network.** Devs callers (and anyone testing) must be allowed to `18.132.201.16,29247`, or the API must run inside their network.
4. **One screen.** A side panel or BI Ask box in the existing app. It posts the question and the user’s bearer token. It shows the short answer. “Show data” is optional. PMs should not need the SQL tab; admins can.
5. **Keep this service in Python.** Call it from the existing app. Do not rewrite it into the EZPS solution for the first release.

### Product behaviour still to build

| Item | Why it waits |
|---|---|
| Multi-turn context | Their UI should send conversation id and the last project / result. The API is single-turn today. |
| Statement timeout | Long SELECTs are not cancelled. Connect timeout is 30s only. |
| Row-level security in SQL Server | Isolation is an app check on the generated SQL, not database RLS. |
| Least-privilege login | Still to be created by EZPS. |
| Answer fixtures | We can execute SQL. We do not yet have signed-off expected numbers for every David question. |
| More certified metrics | Only when a formula is stable. Pareto, probability, and “why” stay exploratory. |
| In-app agent with tools | Later. Tools would be `compile_metric` and `run_select` with the same locks, not a free database agent. |

### Explicitly out of scope for the first inject

- Rebuilding EZPS screens.
- Letting the model hold the connection string.
- Certifying every BI question.
- A knowledge graph or long-term memory store.
- Docker as a requirement. Remote SQL already works without it. A container is optional when they deploy the API.

---

## 8. Known limits (say these in the meeting)

- The model is not a second brain. It follows definitions we wrote. Early-lifecycle “probability” is a comparison of dates and history, not a guaranteed percentage.
- Gemini (lab) has a small daily quota. Production needs a paid endpoint (Gemini, Azure OpenAI, or Bedrock). The security design does not depend on which vendor.
- Exploratory SQL can still be wrong on wording even when it is safe (wrong date, wrong table). Governance warnings retry some of those cases. They do not catch everything.
- `RolePermission` in the database can be thinner than the roles spreadsheet. The database is the source of truth once JWT is on.
- Two older golden checks (cases 43 and 55) have failed structural tests before. They are eval debt, not the ask API path.

---

## 9. What we need from the technical lead

1. JWKS URL, issuer, audience, email/UPN claim.
2. A read-only SQL user on Devs, and who allowlists IPs.
3. Confirmation that `dbo.[User]` and `dbo.RolePermission` are the live sources.
4. Which screen hosts Ask first.
5. Whether end users may see SQL.
6. Confirmation that `dbo.CR` / `dbo.CRDetail` is the change-request log.
7. A place to run the API (VM, container, or IIS reverse proxy to uvicorn) and where secrets live.

---

## 10. Suggested first demo (15 minutes)

1. `GET /health` and `GET /db-smoke`.
2. *Show actual profit margin by project* for org 87. JSON should say `certified` and `semantic_compiler`. SQL should filter `OrganizationID`.
3. One long-tail question. JSON should say `exploratory`. Still one SELECT and the same org filter.
4. Spoken answer first. Open **Show data table** only to prove the numbers.
5. Walk the join: their JWT → `dbo.User` → this API → read-only SQL. No Python inside their solution for v1.

---

## 11. One-sentence summary

A FastAPI service next to EZPS turns an English question into one checked SELECT on the existing database: fixed SQL for known metrics, a guarded model for everything else, with tenant and role designed to come from the real EZPS user once JWT is switched on.
