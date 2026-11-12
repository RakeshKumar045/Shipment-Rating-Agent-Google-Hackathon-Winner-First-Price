# Team TTLH – Shipment Rating Agent Hackathon Implementation Guide

---

## 1. Solution Summary

The **Shipment Rating Agent** calculates an accurate, explainable, pre-booking shipment quote by combining **Google Gemini 2.5 & Embeddings** (for unstructured extraction, semantic policy citations, and plain-English explanations) with an **authoritative Deterministic Python Rating Engine**, orchestrated via **LangGraph** with **mandatory Human-in-the-Loop (HITL)** approval.

It accepts structured or natural-language shipment requests containing:
- Customer account
- Origin and destination postal codes
- Service level (`STANDARD`, `EXPRESS`, `ECONOMY`)
- Package dimensions (`in` or `cm`) and actual weight (`lb` or `kg`) across single or multiple packages
- Commodity category (`GENERAL`, `RETAIL`, `DANGEROUS_GOODS`, etc.)
- Residential delivery and oversize handling indicators

The Agent executes a controlled 13-step state workflow:
1. Screens inputs through **Model Armor** security & PII redaction guardrails.
2. Extracts shipment attributes from natural language (without guessing missing or approximate values).
3. Validates schema constraints and normalizes metric/imperial units.
4. Derives the origin–destination rating zone (`zone_table.csv` / SQL).
5. Calculates package-level dimensional weight and ceiling billable weight.
6. Retrieves the active versioned customer tariff (detecting missing or conflicting contracts).
7. Selects the applicable weight break.
8. Calculates base rate, customer discount, and minimum-charge floor (`max(discounted_base, minimum_charge)`).
9. Applies active weekly fuel surcharge (`fuel_index.json`).
10. Evaluates accessorial eligibility (`RESIDENTIAL`, `OVERSIZE`).
11. Attaches rule citations + semantic tariff policy clauses and generates a grounded explanation.
12. Routes exceptions or oversize shipments to a Rating Specialist and enforces mandatory human approval.
13. Submits approved/overridden quotes to the Mock Carrier Booking API and appends a **SHA-256 hash-chained Decision Log**.

---

## 2. Business Problem

Shipment rating specialists and customer service representatives manually validate dimensions, cross-check zone tables, compute dimensional weight, locate customer rate cards, apply discounts/minimums/fuel/accessorials, and write price explanations—leading to slow quote turnaround, missed surcharges, inconsistent tariff interpretation, and billing disputes.

---

## 3. Target Business Outcomes (Validated Against 36-Case Benchmark)

- **100.0% First-Pass Rating Accuracy** (\$0.00 variance across all 36 benchmark & NL test cases, exceeding the 95% pilot target).
- **~90% Quote Turnaround Time Reduction** (`< 10 ms` deterministic engine calculation + ~45s human review vs ~8 min manual lookup).
- **100% Auditability & Reproducibility** via versioned tariffs, explicit `rule_id` evidence, and tamper-evident SHA-256 decision logs.
- **Zero Autonomous Booking Risk** via hard state-machine HITL enforcement and RBAC role separation.

---

## 4. Hackathon Scope

### In Scope
- Versioned synthetic & real-time uploadable customer tariffs (`CUST-001`, `CUST-002`, conflicting `CUST-004`).
- Parcel shipment rating (single & multi-package, imperial & metric normalization).
- Origin–destination 3-digit prefix zone lookup, dimensional weight (`divisor = 139`), ceiling billable weight.
- Weight-break rate lookup, customer discount, minimum-charge floor, fuel surcharge, residential & oversize accessorials.
- Missing-data interactive CSR recovery (`SHP-1002`), conflicting tariff escalation, and specialist overrides with mandatory reasons.
- Multi-tier TTL/LRU caching, Model Armor guardrails, RBAC, OpenTelemetry tracing, **MCP Server**, and **Google A2A Protocol**.
- Cloud Run + Cloud Build + Cloud SQL PostgreSQL / SQLite deployment.

### Out of Scope
- Dynamic spot-market pricing, multi-carrier rate shopping, customs/duties/taxes, dangerous goods auto-rating (escalated to specialist), and autonomous unapproved booking.

---

## 5. Core Architectural Guardrails

1. **Rules calculate; AI assists**: Gemini never performs pricing arithmetic.
2. **Missing or approximate data is never guessed**: Missing fields or `"approximately"` prompts halt at `MISSING_DATA`.
3. **Every charge is evidenced**: Every `ChargeLine` cites `rule_id`, `tariff_id`, `tariff_version`, and `formula_detail`.
4. **Human approval is mandatory**: `POST /api/v1/quotes/{id}/book` returns `409 Conflict` unless `status` is `APPROVED` or `OVERRIDDEN`.
5. **Overrides require specialist RBAC + reason**: Enforced in API and recorded in the SHA-256 Decision Log.

---

## 6. GCP & Enterprise Agentic Stack (`Build · Scale · Govern · Optimize`)

| Pillar / Layer | GCP / Google Technology | Purpose in Shipment Rating Agent |
|---|---|---|
| **UI & API Runtime** | **Cloud Run** | Hosts FastAPI backend + Rating Workbench SPA (`Dockerfile`, `cloudbuild.yaml`) |
| **Orchestration (`Build`)** | **LangGraph + ADK State Pattern** | Deterministic state transitions & conditional exception routing (`app/agent/workflow.py`) |
| **LLM & Embeddings (`Build`)** | **Vertex AI Gemini 2.5 Flash/Pro + `gemini-embedding-001`** | NL extraction, grounded explanation, and semantic policy clause retrieval (`google-genai`) |
| **Agent Interoperability (`Build`)** | **MCP & Google A2A** | `/mcp/tools`, `/mcp/rpc`, `/.well-known/agent.json`, `/a2a/tasks/send` |
| **Caching & Persistence (`Scale`)** | **Cloud SQL PostgreSQL (JSON) + Multi-Tier TTL/LRU Cache** | Stores tariffs, quotes, and SHA-256 decision logs; sub-2ms fingerprint cache hits |
| **File & Real-Time Ingestion (`Scale`)** | **Cloud Storage + Admin Upload APIs** | Hot-reloads live evaluation tariffs/zones/fuel with automatic cache invalidation |
| **Security & Guardrails (`Govern`)** | **Identity Platform / RBAC + Model Armor + Secret Manager** | Role enforcement (`CSR`, `RATING_SPECIALIST`, `ADMIN`, `AUDITOR`), prompt-injection block, PII masking |
| **Observability (`Optimize`)** | **Cloud Trace (OpenTelemetry) + Cloud Logging + Cloud Monitoring** | Structured JSON logs, span latencies (P50/P95), KPI counters, and 36-case evaluation harness |

---

## 7. High-Level Architecture

```text
┌──────────────────────────────┐     ┌──────────────────────────────┐
│ CSR / Rating Specialist (UI) │     │ Peer Agents (MCP / A2A)      │
└──────────────┬───────────────┘     └──────────────┬───────────────┘
               │ HTTPS + RBAC Headers / Bearer      │ JSON-RPC / A2A
               └─────────────────┬──────────────────┘
                                 ▼
               ┌────────────────────────────────────┐
               │ Cloud Run — FastAPI + Model Armor  │
               │ Rate Limiter · PII Mask · RBAC     │
               └─────────────────┬──────────────────┘
                                 ▼
               ┌────────────────────────────────────┐
               │ LangGraph State Machine Workflow   │
               └───────┬────────────────────┬───────┘
                       │                    │
                       ▼                    ▼
        ┌──────────────────────────┐  ┌──────────────────────────┐
        │ Deterministic Python     │  │ Vertex AI Gemini 2.5 &   │
        │ Rating Engine + Cache    │  │ gemini-embedding-001     │
        └──────────────┬───────────┘  └──────────────────────────┘
                       │
          ┌────────────┴────────────┐
          ▼                         ▼
┌───────────────────┐     ┌─────────────────────────┐
│ Cloud SQL / SQLite│     │ Cloud Trace · Logging · │
│ Quotes & SHA-256  │     │ Monitoring Telemetry    │
│ Decision Audit Log│     └─────────────────────────┘
└───────────────────┘
```

---

## 8. Quickstart, API Reference & GCP Deployment

### Run Locally
```powershell
.\.venv\Scripts\python.exe hello.py
# Workbench UI: http://127.0.0.1:8080
# OpenAPI Docs: http://127.0.0.1:8080/docs
```

### Run Full Unit & 36-Scenario Benchmark Suite
```powershell
.\.venv\Scripts\pytest.exe -v
```

### Key Endpoints
- `POST /api/v1/rating-requests` — Rate structured shipment (`IMPERIAL` or `METRIC`)
- `POST /api/v1/rating-requests/natural-language` — Extract from text via Gemini & rate
- `POST /api/v1/rating-requests/batch` — Real-time evaluation batch shipment rating
- `POST /api/v1/quotes/{quote_id}/approve` | `/reject` | `/override` | `/supply-missing-data` | `/book`
- `POST /api/v1/admin/upload/tariffs` | `/zones` | `/fuel` — Live evaluation hot-reload
- `POST /api/v1/evaluation/run-benchmark` — Execute 36-scenario benchmark & ROI report
- `GET /api/v1/observability/telemetry` & `GET /api/v1/decision-logs`
- `GET /.well-known/agent.json`, `POST /a2a/tasks/send`, `GET /mcp/tools`, `POST /mcp/rpc`

### Deploy to Google Cloud Run
```powershell
.\deploy_gcp.ps1 -ProjectId "your-gcp-project-id" -Region "us-central1"
```
