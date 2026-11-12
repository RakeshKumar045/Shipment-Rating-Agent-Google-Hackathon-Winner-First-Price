# Complete Hackathon Workflow, Agents, Gemini/GCP Models & MCP/A2A Deep-Dive Guide

If you felt confused about **how all the moving parts (UI, FastAPI, LangGraph, Google ADK, Gemini 2.5, Embeddings, Python Rules Engine, Caching, Security, Human-in-the-Loop, MCP, and A2A) fit together**, this guide explains the **entire architecture in plain English**, with visual diagrams and a step-by-step code trace.

---

## 1. The Core Mental Model: "Three Brains Working Together"

Think of your **Shipment Rating Agent** as **three specialized brains** that each have a strict job and never step on each other's toes:

| Brain | Component in Your Code | What It DOES | What It Is FORBIDDEN From Doing |
|---|---|---|---|
| **1. The Language Brain (AI)** | **Vertex AI Gemini 2.5 Flash/Pro** + **Google Embeddings (`text-embedding-005` / `gemini-embedding-001`)** (`app/services/gemini_service.py`) | • Reads messy customer emails/chats and extracts structured JSON (`origin`, `destination`, `dimensions`, `weight`).<br/>• Finds relevant tariff policy paragraphs using vector similarity.<br/>• Writes clear plain-English explanations of the final quote. | **NEVER calculates prices, weights, discounts, or totals!** **NEVER guesses missing dimensions!** |
| **2. The Calculator Brain (Rules)** | **Deterministic Python Rating Engine** (`app/services/rating_engine.py`) | • Validates positive numbers & converts Metric (`cm`/`kg`) to Imperial (`in`/`lb`).<br/>• Looks up the 3-digit postal Zone.<br/>• Computes Dimensional Weight (`L×W×H / 139`) & Ceiling Billable Weight.<br/>• Looks up Customer Tariff weight-break rate, applies 5% Discount, enforces \$18.00 Minimum Charge Floor, adds 18.5% Fuel Surcharge, and adds Residential (+\$5) / Oversize (+\$15) fees. | **NEVER guesses missing fields or approves quotes on its own.** |
| **3. The Traffic Controller & Safety Brain (Workflow + Governance)** | **LangGraph `StateGraph`** (`app/agent/workflow.py`) + **Model Armor** (`app/security/guardrails.py`) + **RBAC** (`app/security/rbac.py`) | • Runs **Model Armor** first to block prompt-injection attacks and mask PII (emails/phones).<br/>• Routes incomplete requests to `MISSING_DATA` and unusual/oversize requests to `HUMAN_REVIEW_REQUIRED`.<br/>• Enforces **Mandatory Human-in-the-Loop (HITL)**: locks carrier booking until a `RATING_SPECIALIST` approves or overrides with a reason.<br/>• Records every step in a **SHA-256 tamper-evident Decision Log**. | **NEVER allows a quote to reach Carrier Booking without Human Approval.** |

---

## 2. Master End-to-End Workflow Diagrams

### 2.1 LangGraph State Machine Diagram (Mermaid)

```mermaid
flowchart TD
    Start(["1. Request Arrives\n(UI Form, NL Email, Batch API, MCP, or A2A)"]) --> RBAC["2. Security Layer 1: RBAC & Rate Limiter\n(CSR / Rating Specialist / Admin / Auditor)"]
    RBAC --> CacheCheck{"3. Scale Layer:\nSHA-256 Quote Cache Hit?"}

    CacheCheck -- "Yes (< 2ms)" --> SaveQuote
    CacheCheck -- "No" --> Armor["4. LangGraph Node 1: MODEL_ARMOR_GUARD\nBlock Prompt Injection + Redact PII"]

    Armor -- "Threat Detected" --> Blocked["Status: INVALID_INPUT\n(Logged in SHA-256 Audit Trail)"]
    Armor -- "Clean & Natural Language Text" --> GeminiExtract["5. LangGraph Node 2: GEMINI_NL_EXTRACTION\nGemini 2.5 Flash extracts JSON (Never guesses!)"]
    Armor -- "Clean & Structured Form/JSON" --> ValidateNorm

    GeminiExtract --> ApproxCheck{"Approximate words?\n('about', 'approx')"}
    ApproxCheck -- "Yes" --> MissingState["Status: MISSING_DATA\nCSR Interactive Recovery Form"]
    ApproxCheck -- "No" --> ValidateNorm["6. LangGraph Node 3: DETERMINISTIC_RULES_ENGINE\n Step A: Validate & Normalize Units (cm/kg -> in/lb)"]

    ValidateNorm -- "Negative / Zero / Empty" --> InvalidState["Status: INVALID_INPUT\nReject & Request Correction"]
    ValidateNorm -- "Null Dimension / Zip" --> MissingState

    ValidateNorm -- "Valid Inputs" --> ScopeTariffZone["Step B: Check Commodity, Zone Matrix & Customer Tariff"]
    ScopeTariffZone -- "DG / Unmapped Zone / Express / Conflicting Tariffs" --> EscalateState["Status: HUMAN_REVIEW_REQUIRED\nRoute to Rating Specialist"]

    ScopeTariffZone -- "Single Active Tariff & Valid Zone" --> CalcMath["Step C: Deterministic Pricing Math\nDim Wt -> Billable Wt -> Weight Break -> Base Rate\n-> Discount -> Min Charge Floor -> Fuel -> Accessorials"]

    CalcMath --> SemanticExplain["7. LangGraph Node 4: EVIDENCE_AND_EXPLANATION\n• Google Embeddings attach Policy Clauses\n• Gemini 2.5 generates grounded explanation"]

    SemanticExplain --> SaveQuote["8. LangGraph Node 5: PERSIST & AUDIT\nStatus: PENDING_APPROVAL\n(+ requires_human_review=true if Oversize > 30 in)"]

    MissingState --> CSRFix["CSR Supplies Missing Height/Zip\nPOST /quotes/{id}/supply-missing-data"]
    CSRFix --> ValidateNorm

    EscalateState --> HITLGate
    SaveQuote --> HITLGate{"9. MANDATORY HUMAN-IN-THE-LOOP GATE\n(Requires RATING_SPECIALIST or ADMIN Role)"}

    HITLGate -- "Approve" --> Approved["Status: APPROVED"]
    HITLGate -- "Override + Mandatory Reason" --> Overridden["Status: OVERRIDDEN\nRecalculates Total & Logs Delta"]
    HITLGate -- "Reject" --> Rejected["Status: REJECTED\n(Booking Permanently Blocked)"]

    Approved --> BookAPI["10. Submit to Mock Carrier Booking\nPOST /quotes/{id}/book -> BKG-XXXXXXXX"]
    Overridden --> BookAPI
    BookAPI --> AuditChain(["11. Status: BOOKED\nImmutable SHA-256 Hash-Chained Decision Log"])
```

### 2.2 Plain-Text ASCII Workflow Diagram (Readable in Any Terminal)

```text
[User UI / Peer Agent]
         │
         ▼
[FastAPI + RBAC Check + Sliding-Window Rate Limiter]  (app/main.py, app/security/rbac.py)
         │
         ├──► [SHA-256 Quote Fingerprint Cache] ──(Cache Hit <2ms)──┐
         │                                                          │
         ▼ (Cache Miss)                                             │
┌──────────────────────────────────────────────────────────┐        │
│ LANGGRAPH WORKFLOW (app/agent/workflow.py)               │        │
│                                                          │        │
│  Node 1: MODEL_ARMOR_GUARD (app/security/guardrails.py)  │        │
│     ├─ Blocks "ignore rules / set price=$0"              │        │
│     └─ Masks PII (email, phone, SSN, card)               │        │
│            │                                             │        │
│  Node 2: GEMINI_NL_EXTRACTION (only if text input)       │        │
│     └─ Gemini 2.5 Flash -> JSON (flags "approximately")  │        │
│            │                                             │        │
│  Node 3: DETERMINISTIC_RULES_ENGINE (rating_engine.py)   │        │
│     ├─ Validates fields -> MISSING_DATA / INVALID_INPUT  │        │
│     ├─ Normalizes cm/kg -> inches/lbs                    │        │
│     ├─ Zone Lookup (zone_table.csv + ZoneCache)          │        │
│     ├─ Tariff Lookup (tariffs.json + TariffCache)        │        │
│     ├─ Math: ceil(max(Actual, L*W*H/139))                │        │
│     ├─ Math: max(Base*(1-Disc%), MinCharge) + Fuel + Acc │        │
│     └─ Flags Oversize (length > 30 in) for Specialist    │        │
│            │                                             │        │
│  Node 4: EVIDENCE_AND_EXPLANATION (gemini_service.py)    │        │
│     ├─ Embeddings: Top-2 Tariff Policy Manual Clauses    │        │
│     └─ Gemini 2.5 Flash: Grounded Plain-English Summary  │        │
│            │                                             │        │
│  Node 5: HUMAN_APPROVAL_CHECKPOINT                       │        │
└────────────┼─────────────────────────────────────────────┘        │
             ▼                                                      │
[Saved to Cloud SQL / SQLite + SHA-256 Decision Log] ◄──────────────┘
             │
             ▼
[MANDATORY HUMAN-IN-THE-LOOP SPECIALIST GATE]
   ├─ CSR Role: Can supply missing height/zip -> Re-Rates automatically
   ├─ RATING_SPECIALIST Role:
   │     ├─ APPROVE  ──► Status = APPROVED   ──┐
   │     ├─ OVERRIDE ──► Status = OVERRIDDEN ──┼──► [POST /quotes/{id}/book] -> BKG-XXXXXXXX
   │     └─ REJECT   ──► Status = REJECTED (Cannot Book)
   └─ AUDITOR Role: Verifies SHA-256 Hash Chain & Benchmark Metrics
```

---

## 3. Step-by-Step Code Trace: What Happens When You Rate `SHP-1001`?

Here is the exact journey of **Act 1 (`SHP-1001`: 10001 -> 60601, `24 × 18 × 16 in`, `42 lb`, Residential)**:

1. **Browser UI (`app/static/app.js`)**:
   - Sends `POST /api/v1/rating-requests` with header `X-User-Role: RATING_SPECIALIST`.
2. **Security & Identity (`app/security/rbac.py`)**:
   - `resolve_principal()` verifies your role is allowed to create rating requests.
3. **Idempotency Cache (`app/cache/cache_manager.py`)**:
   - Computes a SHA-256 fingerprint of `(normalized_shipment + active_tariff_version)`. First time = Cache Miss; second identical request = instant `< 2 ms` Cache Hit!
4. **Node 1 — `node_model_armor_guard` (`app/agent/workflow.py`)**:
   - Calls `inspect_and_sanitize_text()`. No prompt injection found -> passes in `~0.1 ms`.
5. **Node 3 — `node_deterministic_rate` (`app/services/rating_engine.py`)**:
   - **Zone**: Prefix `100` -> `606` matches `ZONE-100-606` = **Zone 2**.
   - **Dimensional Weight**: `(24 × 18 × 16) / 139 = 6912 / 139 = 49.7266...` -> **`49.73 lb`**.
   - **Billable Weight**: `ceil(max(42, 49.7266))` = **`50 lb`**.
   - **Weight Break**: `50 lb` matches `20.01–50.00 lb` (`RATE-W20-50`), Zone 2 base rate = **`$42.00`**.
   - **Discount & Minimum Floor**: `$42.00 × (1 - 0.05) = $39.90`. Compare against `minimum_charge = $18.00`: `max($39.90, $18.00)` = **`$39.90`** (`Adjusted Base`).
   - **Fuel Surcharge**: `$39.90 × 18.5%` (`FUEL-2025-W01`) = **`$7.38`**.
   - **Accessorials**: `residential_delivery = true` matches `ACC-RES-001` = **`$5.00`**.
   - **Final Authoritative Total**: `$39.90 + $7.38 + $5.00` = **`$52.28 USD`**.
6. **Node 4 — `node_semantic_grounding_and_explain` (`app/services/gemini_service.py`)**:
   - Embeds the shipment context with `text-embedding-005` / `gemini-embedding-001` to attach the top-2 policy clauses (`POL-ACC-RES`, `POL-DIM-139`).
   - Generates the plain-English explanation and runs `verify_explanation_integrity()` to guarantee `$52.28` appears accurately.
7. **Persistence & Tamper-Evident Audit (`app/services/data_repository.py`)**:
   - Saves quote `QTE-XXXXXXXX` with `status = PENDING_APPROVAL` and chains a new `DecisionLog` record using `SHA-256(prev_hash + canonical_payload)`.
8. **Human Approval & Booking (`app/services/booking_service.py`)**:
   - Trying `POST /api/v1/quotes/{id}/book` right now fails with **`409 Conflict`**!
   - Only after a `RATING_SPECIALIST` calls `POST /api/v1/quotes/{id}/approve` does `status` become `APPROVED`, unlocking `POST /api/v1/quotes/{id}/book` -> `BKG-XXXXXXXX`!

---

## 4. How Agents, Gemini/GCP Models & Functional Skills Work Together

### Why Do We Have Both **LangGraph** AND **Google ADK (`google-adk`)**?
In your architecture documents (`GCP_Architecture_Document.pdf` vs `Ship_Rating_Agent_technical_implementation.pdf`), one document recommended **Google ADK** and the other recommended **LangGraph**. To give you the strongest possible hackathon submission, **we implemented both cleanly over the exact same deterministic engine**:

1. **LangGraph `StateGraph` (`app/agent/workflow.py`)**:
   - Powers the main **Rating Workbench UI** and REST APIs because a strict, predictable **State Machine** (`RECEIVED -> VALIDATE -> CALCULATE -> EXPLAIN -> HITL`) guarantees every single step happens in a fixed auditable sequence.
2. **Native Google ADK Agent (`app/agent/gcp_adk_agent.py`)**:
   - Defines `root_agent = Agent(name="shipment_rating_adk_agent", model="gemini-2.5-flash", tools=[...])` using Google's official `google-adk` SDK!
   - Gives Gemini 4 deterministic Python `FunctionTool`s (`lookup_zone_tool`, `retrieve_customer_tariff_tool`, `calculate_deterministic_quote_tool`, `get_decision_audit_log_tool`) so it can also run natively inside `adk web` or **Vertex AI Agent Engine**!

### Summary of All Models & Functional Skills in Your Project

| Layer / Pillar | Model or Skill | Exact Role in Workflow |
|---|---|---|
| **LLM (Fast)** | `gemini-2.5-flash` (Vertex AI) | Extracts JSON from unstructured CSR emails (`< 1.5s`) and writes plain-English quote explanations. |
| **LLM (Reasoning)** | `gemini-2.5-pro` (Vertex AI) | Configured for complex multi-rule tariff conflict & exception reasoning. |
| **Embeddings** | `text-embedding-005` & `gemini-embedding-001` | Computes cosine similarity against `TARIFF_POLICY_KNOWLEDGE_BASE` to cite policy manual clauses without touching pricing math. |
| **Skill 1: Unit Normalization** | `validate_and_normalize_inputs()` | Converts `cm -> in` and `kg -> lb` (`SHP-2009`) and maps `"Ground" -> "STANDARD"`. |
| **Skill 2: Zone & Tariff Lookup** | `lookup_zone()` & `get_customer_tariffs()` | Retrieves SQL/CSV zone & versioned tariff with `TTLLRUCache` acceleration. |
| **Skill 3: Authoritative Pricing** | `evaluate_shipment()` | Executes dimensional weight, weight-break, discount, minimum-charge floor, fuel, and accessorial math. |
| **Skill 4: Model Armor Guard** | `inspect_and_sanitize_text()` | Blocks adversarial prompt injection and redacts `EMAIL`, `PHONE`, `SSN`, and `CREDIT_CARD` PII. |
| **Skill 5: Cryptographic Audit** | `compute_audit_hash()` | Links every `DecisionLog` row in an immutable SHA-256 hash chain. |
| **Skill 6: Benchmark Optimizer** | `run_full_benchmark()` | Runs all 36 synthetic + extended + invalid + NL test cases and verifies 100% accuracy & \$0.00 variance. |

---

## 5. Deep-Dive: How MCP & Google A2A Work in Your Hackathon Solution

A very common question is: **"Does the Website UI use MCP, or who uses MCP and A2A?"**

Here is the crystal-clear distinction:
- **Your Website UI (`http://127.0.0.1:8080/`)** is used by **Human CSRs and Rating Specialists** via standard **REST APIs (`/api/v1/...`)**.
- **MCP (`/mcp/...`)** and **Google A2A (`/.well-known/agent.json`, `/a2a/...`)** allow **other AI Agents, Enterprise Copilots, and AI IDEs** across your company to use your Shipment Rating Agent **without copy-pasting pricing formulas or hallucinating rates!**

```mermaid
flowchart LR
    subgraph Humans["Human Users (Browser)"]
        UI["Rating Workbench UI\n(app/static)"]
    end

    subgraph ExternalAI["External AI Ecosystem"]
        IDE["AI Assistants / Copilots\n(Gemini CLI, Claude, Agent Studio)"]
        PeerAgent["Upstream Enterprise Agents\n(Order Intake / CRM Agent)"]
    end

    subgraph YourServer["Your Shipment Rating Agent Server (Cloud Run)"]
        REST["REST API v1\n(/api/v1/rating-requests)"]
        MCP["MCP Tool Server\n(/mcp/tools & /mcp/rpc)"]
        A2A["Google A2A Endpoint\n(/.well-known/agent.json & /a2a/tasks/send)"]
        Core["LangGraph + Deterministic Python Engine\n+ Mandatory HITL Queue"]
    end

    UI -- "HTTPS JSON" --> REST
    IDE -- "MCP JSON-RPC 2.0" --> MCP
    PeerAgent -- "A2A Task Protocol" --> A2A

    REST --> Core
    MCP --> Core
    A2A --> Core
```

### 5.1 How MCP (Model Context Protocol) Works (`app/protocols/mcp_server.py`)
**MCP** is an open standard ("like a USB-C port for AI tools") that lets any LLM client discover and call tools on your server over **JSON-RPC 2.0**.

1. **Tool Discovery (`GET /mcp/tools` or JSON-RPC `tools/list`)**:
   External AI clients discover 4 safe, deterministic tools:
   - `lookup_shipping_zone` — Resolve origin & destination zip codes to Zone 1/2/3.
   - `retrieve_customer_tariff` — Fetch active customer contract rates, divisor, discount, and fuel percentage.
   - `calculate_shipment_quote` — Run the full LangGraph + Deterministic Engine and create a quote (`PENDING_APPROVAL`).
   - `get_quote_decision_audit` — Fetch the SHA-256 Decision Log for a quote.

2. **Live MCP JSON-RPC Call Example (`POST /mcp/rpc`)**:
   ```json
   {
     "jsonrpc": "2.0",
     "id": 101,
     "method": "tools/call",
     "params": {
       "name": "lookup_shipping_zone",
       "arguments": {
         "origin_postal_code": "10001",
         "destination_postal_code": "60601"
       }
     }
   }
   ```
   **Response**:
   ```json
   {
     "jsonrpc": "2.0",
     "id": 101,
     "result": {
       "structuredContent": {
         "mapped": true,
         "zone": 2,
         "rule_id": "ZONE-100-606",
         "origin_prefix": "100",
         "destination_prefix": "606"
       }
     }
   }
   ```

### 5.2 How Google A2A (Agent-to-Agent Protocol) Works (`app/protocols/a2a_router.py`)
While **MCP** exposes individual *tools/functions*, **Google A2A** lets two independent **autonomous agents** collaborate on stateful, long-running tasks (including waiting for Human-in-the-Loop approval!).

1. **Agent Discovery (`GET /.well-known/agent.json`)**:
   Publishes your **Agent Card** advertising skills (`rate-structured-shipment`, `rate-natural-language-request`) and `"humanInTheLoop": true`.
2. **Task Handoff (`POST /a2a/tasks/send`)**:
   An upstream *Order Management Agent* sends a natural-language customer email or JSON payload to `/a2a/tasks/send`.
   - Your Shipment Rating Agent runs LangGraph + Deterministic Rating Engine, creates Quote `QTE-XXXXXXXX` (`$52.28`), and returns A2A state **`"input-required"`** (`quote_status: "PENDING_APPROVAL"`), telling the peer agent: *"Quote is calculated at \$52.28, awaiting human Rating Specialist approval in the Workbench."*
3. **Task Status Check (`GET /a2a/tasks/{quote_id}`)**:
   Once your human Rating Specialist clicks **Approve** in the Workbench UI, the peer agent checks `/a2a/tasks/{quote_id}` and sees A2A state **`"completed"`** (`quote_status: "APPROVED"`), allowing downstream order processing to proceed safely!
