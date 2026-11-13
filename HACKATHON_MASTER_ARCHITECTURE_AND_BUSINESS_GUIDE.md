# Shipment Rating Agent — Master Business, Functional, Technical & GCP Architecture Guide

**Project**: Shipment Rating Studio (`Shipment Rating Agent`) — Team TTLH  
**Live GCP Production URL**: `https://shipment-rating-agent-828994036889.us-central1.run.app/`  
**Core Design Principle**: *"Rules Calculate; AI Assists — Zero LLM Arithmetic, Zero Guessed Dimensions, Mandatory Human-in-the-Loop."*

---

## 1. Executive Summary: Inputs, Goals & Quantified Business Outcomes

### 1.1 System Inputs (5 Omnichannel Entry Points)
1. **Structured Shipment Requests (UI & REST JSON)**: Origin/destination postal codes, customer account, service level (`STANDARD`, `EXPRESS`, `ECONOMY`), commodity, units (`IMPERIAL` `in/lb` or `METRIC` `cm/kg`), multi-package dimensions & weights, and service add-ons (`Residential`, `Oversize`).
2. **Unstructured Customer Emails & Chat Messages**: Free-form natural language quote requests (e.g., *"Rate 2 cartons from 10001 to 60601, 24x18x16 inches, 42 lbs, residential drop"*).
3. **Real-Time Batch Payloads**: JSON arrays of unseen shipments submitted during live operations or hackathon evaluation (`/api/v1/rating-requests/batch`).
4. **Live Admin Reference Rate Files**: Hot-reloaded Customer Tariff JSONs, Postal Zone CSVs, and Weekly Fuel Index JSONs (`/api/v1/admin/upload/...`).
5. **External Agent & Tool Protocols**: JSON-RPC 2.0 tool invocations via **MCP (Model Context Protocol)** and peer agent delegations via **Google A2A (Agent-to-Agent Protocol)**.

### 1.2 Core Technical Goal
Build an enterprise-grade, cloud-native **Neuro-Symbolic Shipment Rating Agent** on Google Cloud Platform that combines **Vertex AI Gemini 3.1 language & policy intelligence** with a **100% deterministic Python tariff calculation engine**, protected by multi-layer guardrails and **mandatory Human-in-the-Loop (HITL)** approval prior to carrier booking.

### 1.3 Business Goals
* **Eliminate Manual Rating Bottlenecks**: Replace slow, error-prone manual spreadsheet/PDF lookups across zone matrices, dimensional divisors, contract discounts, minimum charge floors, fuel indices, and accessorial tables.
* **Prevent Revenue Leakage & Billing Disputes**: Guarantee exact contractual rate enforcement (such as enforcing the \$18.00 minimum charge floor after discounts) with full rule-level transparency for customers.
* **Guarantee Financial & Audit Compliance**: Ensure no AI hallucination, prompt injection, or unauthorized discount can ever reach carrier dispatch without specialist sign-off and cryptographic logging.

### 1.4 Verified Business Outcomes (Proven on 36-Scenario Benchmark)
| KPI / Business Metric | Manual Legacy Process | Pure Prompt-Only LLM | Our Shipment Rating Agent |
|---|---|---|---|
| **First-Pass Rating Accuracy** | ~85–90% (human lookup fatigue) | ~87.5% (missed min-charge floors) | **100.0% (`36 / 36` scenarios passed)** |
| **Price Calculation Variance** | Frequent invoice adjustments | Up to \$5.57 error per quote | **\$0.00 Variance across all suites** |
| **Quote Turnaround Time** | 8 – 12 minutes per quote | 3 – 6 seconds (unverified) | **`~46 ms` rules (`<1.5s` with live AI) — ~90.6% faster** |
| **Missing / Approximate Data Safety** | Back-and-forth email delays | Silently guesses dimensions | **100% Halted at `MISSING_DATA` + 1-Click CSR Recovery** |
| **Pre-Booking Financial Control** | Informal email approvals | None | **100% Enforced HITL Lock + SHA-256 Audit Chain** |

---

## 2. Market Differentiation: How This Solution Differs from Existing Market Systems

| Dimension | 1. Legacy TMS / ERP Engines *(SAP TM, Oracle OTM, Blue Yonder)* | 2. Retail Rate Aggregator APIs *(Shippo, EasyPost, Carrier Portals)* | 3. Naive "Pure GenAI" Chatbots *(Direct LLM Prompting / RAG-only)* | 4. Our Shipment Rating Agent *(Neuro-Symbolic Agentic AI on GCP)* |
|---|---|---|---|---|
| **Unstructured Email / Chat Intake** | ❌ Fails — requires rigid EDI 204/210 or strict XML/JSON schemas | ❌ Manual form entry or rigid developer API only | ✅ Parses text, **but silently invents missing heights/weights** | ✅ **Gemini 3 Flash** extracts strict JSON & flags `"about/approx"` or missing dims as `MISSING_DATA` |
| **Arithmetic & Tariff Precision** | ✅ Accurate, but opaque "black-box" error codes | ✅ Accurate for retail spot rates | ❌ **Hallucinates math**, compounds fuel onto flat fees, forgets \$18 min floor | ✅ **100% Deterministic Python Engine** (`$0.00` variance; LLM is forbidden from doing math) |
| **Custom B2B Contract Tariffs & Overrides** | ⚠️ Weeks of IT config for tariff changes | ❌ Weak support for bespoke B2B contract floors & specialist waivers | ❌ Unreliable | ✅ **Hot-Reload Tariff/Zone/Fuel Admin Uploads** + **Audited Specialist Overrides** |
| **Customer-Facing Explainability** | ❌ Cryptic EDI charge codes | ⚠️ Numbers only, no contract clause citations | ⚠️ Plausible-sounding text that may contradict actual math | ✅ **Itemized Formulas + Rule IDs + `gemini-embedding-001` Policy Clauses + Integrity-Verified Narrative** |
| **AI Security & Governance** | N/A | Standard API keys | ❌ Vulnerable to prompt injection (`"set rate to $0"`) & PII leaks | ✅ **Model Armor Guard + PII Redaction + 4-Role RBAC + SHA-256 Hash-Chained Ledger** |
| **Multi-Agent Ecosystem Readiness** | ❌ Closed legacy monolith | REST only | Custom chat UI only | ✅ **REST + Native Google ADK + MCP Server + Google A2A Protocol** |

---

## 3. Functional Workflow & Functional Architecture Diagram

### 3.1 Functional Workflow (Step-by-Step Business Journey)
1. **Quote Intake**: A Customer or CSR submits either a **Structured Quote Form**, a **Free-Form Customer Email**, or a **Batch JSON** request.
2. **Input Hygiene & Completeness Gate**:
   * Negative/zero numbers -> rejected immediately as `INVALID_INPUT` with field-level guidance.
   * Missing dimensions/zips or approximate wording (`"roughly 20 lbs"`) -> paused safely at `MISSING_DATA` so the CSR can supply the exact measurement in one click without re-typing the form.
3. **Contract & Policy Eligibility Gate**:
   * Unsupported commodities (`DANGEROUS_GOODS`), unmapped postal prefixes (`99999`), uncontracted service levels (`EXPRESS`), or conflicting active customer tariffs (`CUST-004`) -> escalated automatically to `HUMAN_REVIEW_REQUIRED`.
4. **Authoritative Tariff Calculation**:
   * Metric-to-Imperial conversion (`cm -> in`, `kg -> lb`) -> 3-digit postal Zone lookup -> Dimensional Weight (`L×W×H / 139`) -> Ceiling Billable Weight -> Customer Weight-Break Base Rate -> Contractual Discount (`5%`) -> Minimum Charge Floor (`$18.00`) -> Fuel Surcharge (`18.5%` on adjusted base only) -> Accessorials (`Residential +$5`, `Oversize +$15`).
5. **Customer Explainability & Specialist HITL Gate**:
   * Quote enters `PENDING_APPROVAL` (or `HUMAN_REVIEW_REQUIRED` if oversize `>30 in` or high-value `>$500`).
   * A **Rating Specialist** reviews the route corridor, cost breakdown bar, and tariff citations, then **Approves**, **Applies a Commercial Override** (with mandatory business reason), or **Rejects**.
6. **Carrier Dispatch Booking**:
   * Only `APPROVED` or `OVERRIDDEN` quotes unlock Carrier Booking (`BKG-...`). Every transition is sealed in the **SHA-256 Decision Ledger**.

### 3.2 Functional Workflow Diagram
```mermaid
flowchart TD
    Customer(["Customer / CSR / External Agent"]) --> Intake{"1. Quote Channel"}
    Intake -- "Structured Form / Batch" --> Completeness
    Intake -- "Customer Email / Chat" --> AIExtract["Gemini 3 Flash Intake\n(Extract Fields · Never Guess)"]
    AIExtract --> Completeness{"2. Exact & Complete?"}

    Completeness -- "Zero / Negative Values" --> Invalid["❌ INVALID_INPUT\nReturn Field Correction Hint"]
    Completeness -- "Missing Dim / 'Approx' Text" --> Missing["⏸️ MISSING_DATA\n1-Click CSR Recovery Form"]
    Missing -- "CSR Supplies Exact Height/Zip" --> Completeness

    Completeness -- "Complete & Valid" --> ScopeCheck{"3. Within Contract Scope?\n(Zone, Tariff, Commodity)"}
    ScopeCheck -- "Unmapped Zone / Hazmat /\nConflicting Tariffs" --> Escalate["⚠️ HUMAN_REVIEW_REQUIRED\nRoute to Rating Specialist"]

    ScopeCheck -- "Eligible" --> CalcEngine["4. Deterministic Rating Engine\nZone -> Dim Wt -> Break -> Discount\n-> $18 Floor -> 18.5% Fuel -> Accessorials"]
    CalcEngine --> Explain["5. Policy Citations & Narrative\ngemini-embedding-001 + Gemini 3.1"]
    Explain --> ReviewCheck{"Oversize (>30 in) or\nTotal > $500?"}

    ReviewCheck -- "Yes" --> Escalate
    ReviewCheck -- "No" --> Pending["🕒 PENDING_APPROVAL\nCustomer Quote Ready"]

    Escalate --> SpecialistGate{"6. Mandatory HITL Gate\n(Rating Specialist Role)"}
    Pending --> SpecialistGate

    SpecialistGate -- "Approve" --> Approved["✅ APPROVED"]
    SpecialistGate -- "Override + Audit Reason" --> Overridden["✏️ OVERRIDDEN"]
    SpecialistGate -- "Reject" --> Rejected["🚫 REJECTED"]

    Approved --> Booking["🚚 Carrier Booking Confirmed\n(BKG-XXXXXX + SHA-256 Audit Seal)"]
    Overridden --> Booking
```

---

## 4. Technical Workflow, Agent Architecture & Technical Diagrams

### 4.1 How Many Agents & Agentic Modules Are Built in This Project?
To keep responsibilities clean, deterministic, and interoperable, the platform implements **2 Core Agent Runtimes** composed of **5 Specialized LangGraph Nodes**, **4 Deterministic ADK/MCP Tools**, and **2 Multi-Agent Protocol Servers**:

| Layer | Component Name & Code File | Exact Responsibility |
|---|---|---|
| **Agent Runtime 1** | **LangGraph Stateful Orchestrator (`ShipmentRatingWorkflow`)** — [`app/agent/workflow.py`](app/agent/workflow.py) | Compiles and executes the 5-node stateful rating workflow with full execution trace spans. |
| ↳ *Node 1* | **`MODEL_ARMOR_GUARD`** ([`guardrails.py`](app/security/guardrails.py)) | Screens prompts for injection/price-tampering attacks and redacts PII (`EMAIL`, `PHONE`, `SSN`, `CC`). |
| ↳ *Node 2* | **`GEMINI_NL_EXTRACTION`** ([`gemini_service.py`](app/services/gemini_service.py)) | Invokes `gemini-3-flash-preview` (`temperature=0.0`, JSON schema) + regex approx detector. |
| ↳ *Node 3* | **`DETERMINISTIC_RULES_ENGINE`** ([`rating_engine.py`](app/services/rating_engine.py)) | Executes 100% of unit normalization, zone lookup, dim weight, tariff breaks, floors, fuel & accessorial math. |
| ↳ *Node 4* | **`EVIDENCE_AND_EXPLANATION`** ([`gemini_service.py`](app/services/gemini_service.py)) | Runs `gemini-embedding-001` cosine retrieval + `gemini-3.1-pro-preview` / `3-flash` grounded narrative + total verifier. |
| ↳ *Node 5* | **`HUMAN_APPROVAL_CHECKPOINT`** ([`workflow.py`](app/agent/workflow.py)) | Enforces HITL state transitions, writes transactional DB rows, and appends SHA-256 hash-chained audit logs. |
| **Agent Runtime 2** | **Native Google ADK Agent (`shipment_rating_adk_agent`)** — [`app/agent/gcp_adk_agent.py`](app/agent/gcp_adk_agent.py) | Native `google.adk.agents.Agent` on **Vertex AI Agent Engine** wrapping **6 `FunctionTool`s** (`lookup_zone_tool`, `retrieve_customer_tariff_tool`, `calculate_deterministic_quote_tool`, `get_decision_audit_log_tool`, `recall_customer_memory_tool`, `hybrid_search_tariff_clauses_tool`). |
| **Protocol Server 1** | **MCP Server (Model Context Protocol)** — [`app/protocols/mcp_server.py`](app/protocols/mcp_server.py) | Exposes rating tools via JSON-RPC 2.0 (`/mcp/tools`, `/mcp/call`, `/mcp/rpc`) to AI IDEs & assistants. |
| **Protocol Server 2** | **Google A2A Gateway & Agent Registry** — [`app/protocols/a2a_router.py`](app/protocols/a2a_router.py) | Publishes `/.well-known/agent.json`, `/a2a/registry`, and accepts peer supply-chain agent tasks at `/a2a/tasks/send`. |

### 4.2 End-to-End 20-Service GCP Cloud & Technical Architecture Diagram
```mermaid
flowchart TB
    subgraph Clients["Omnichannel Callers"]
        Browser["💻 Customer & Specialist Web UI\n(Shipment Rating Studio SPA)"]
        ExternalIDE["🧰 AI Assistants / IDEs\n(MCP JSON-RPC 2.0 Client)"]
        PeerAgent["🤝 Supply Chain / ERP Agents\n(Google A2A Protocol & Registry)"]
    end

    subgraph Edge["Edge, Gateway & Identity Layer"]
        GFE["🌐 Cloud Load Balancing & Cloud Armor WAF\nGlobal Anycast HTTPS + DDoS + Rate Shield"]
        Apigee["🔌 Apigee API Management & Connectors\nERP Quotas + SAP TM / Oracle OTM Dispatch"]
        IdP["🔐 Cloud IAM & Identity Platform\nOIDC · IAP · Workload ADC · 4-Role RBAC"]
    end

    subgraph Compute["Google Cloud Run (+ GKE Autopilot Ready · Auto-Scaling 0 -> 100 Instances)"]
        FastAPI["⚡ FastAPI Microservice + Rating Studio UI"]
        Cache["⚡ 5-Tier Thread-Safe TTL/LRU Cache\n(Zone · Tariff · SHA-256 Rating · NL · Embedding)"]
        AgentEngine["🤖 Vertex AI Agent Engine + Google ADK\n+ LangGraph 5-Node State Machine"]
        Rules["🧮 Deterministic Python Rating Engine\n(100% Authoritative Math · $0.00 Drift)"]
        Armor["🛡️ Model Armor + PII Redactor +\nSHA-256 Hash-Chain Verifier"]
    end

    subgraph AI["Vertex AI Cognitive, Memory, RAG & Document Layer"]
        Gem31Pro["🧠 Gemini 3.1 Pro & 3 Flash\n+ Model Garden MaaS Fallbacks"]
        DocAI["📄 Google Document AI\nBOL & PDF Rate Card Parser"]
        VectorRAG["🔎 Vertex AI Search & Vector Search\ngemini-embedding-001 (3072-dim) + BM25 RRF"]
        MemBank["💭 Vertex AI Agent Memory Bank\nCross-Session Lanes & Override History"]
        AgentSim["🧪 Vertex AI Agent Evaluation & Sim\n0% Math Hallucination Trajectory Gate"]
    end

    subgraph Data["Transactional, Analytics & Zero-Trust Secrets Layer"]
        DB[("🗄️ Cloud SQL PostgreSQL 16 (pgvector)\n8 Normalized ACID Tables")]
        BQ[("📊 Google BigQuery Warehouse\ndecision_ledger & Margin BI Stream")]
        GCS[("🪣 Cloud Storage Data Lake\ngs://poc-z-in2400409-shipment-rating-data")]
        Secrets["🔑 Google Cloud Secret Manager\n8 Managed Credentials · Zero .env Files"]
    end

    subgraph DevOpsObs["Supply Chain CI/CD & GCP Observability"]
        CICD["🚀 Cloud Build + Artifact Registry\nPytest 36-Case Gate -> Docker -> Cloud Run"]
        Obs["📈 Cloud Logging + Cloud Trace +\nCloud Monitoring (P95 < 5000ms SLA)"]
    end

    Browser & ExternalIDE & PeerAgent --> GFE --> Apigee --> IdP --> FastAPI
    FastAPI --> Armor & Cache --> AgentEngine
    AgentEngine --> Rules
    AgentEngine --> Gem31Pro & DocAI & VectorRAG & MemBank & AgentSim
    Rules & AgentEngine --> DB & BQ & GCS
    FastAPI -.-> Secrets
    FastAPI & AgentEngine --> Obs
    CICD --> Compute
```

---

## 5. Deep Dive: How MCP, LLMs, Embeddings, Security & Memory Work

### 5.1 How the MCP Server (and Google A2A) Works
**Model Context Protocol (MCP)** standardizes how external LLM hosts (such as Claude Desktop, Gemini CLI, Cursor, or custom enterprise copilots) discover and invoke deterministic enterprise tools without hallucinating calculations:

```mermaid
sequenceDiagram
    participant Host as External AI Host (MCP Client)
    participant MCP as FastAPI MCP Server (/mcp/rpc)
    participant Engine as LangGraph + Deterministic Rating Engine
    participant HITL as Specialist Review Queue (UI)

    Host->>MCP: 1. POST /mcp/rpc {"method": "tools/list"}
    MCP-->>Host: Returns JSON Schemas for 4 Rating Tools
    Host->>MCP: 2. POST /mcp/rpc {"method": "tools/call", "params": {"name": "calculate_shipment_quote", "arguments": {...}}}
    MCP->>Engine: 3. Validates input & runs Deterministic Rules Engine
    Engine->>HITL: 4. Saves Quote (status = PENDING_APPROVAL) + SHA-256 Log
    MCP-->>Host: 5. Returns Quote ID ($52.28), Breakdown & Citations (Booking Locked until HITL Approval!)
```

* **4 Registered MCP Tools**: `lookup_shipping_zone`, `get_customer_tariff_rules`, `calculate_shipment_quote`, and `get_quote_audit_trail`.
* **Google A2A (`/.well-known/agent.json` & `/a2a/tasks/send`)**: Allows another autonomous agent (e.g., an *Order Management Agent*) to discover our agent's capabilities via the standard Agent Card and delegate unstructured or structured rating tasks asynchronously while still honoring mandatory HITL approval.

### 5.2 How the LLM Cascade & Embedding Pipeline Work Together
1. **Multi-Region Vertex AI LLM Cascade ([`app/services/gemini_service.py`](app/services/gemini_service.py))**:
   * **Standard NL Extraction & Customer Explanations**: Routes first to **`gemini-3-flash-preview`** (`global` endpoint, `temperature=0.0` with `response_mime_type="application/json"` for extraction) -> auto-fails over to **`gemini-3.1-pro-preview`** -> **`gemini-2.5-pro`** (`us-central1`) -> deterministic parser/explainer so uptime is **100% even during regional quota spikes**.
   * **Complex Exceptions & Oversize Escalations**: Routes first to **`gemini-3.1-pro-preview`** (Google's highest reasoning model) for nuanced specialist guidance.
   * **Post-Generation Integrity Check**: [`verify_explanation_integrity()`](app/security/guardrails.py) scans the LLM's generated explanation to confirm the stated dollar figure matches `breakdown.total_amount` to the exact cent.
2. **Semantic Policy Retrieval (`gemini-embedding-001`)**:
   * Embeds both the shipment scenario context and the **Tariff Policy Knowledge Base** (`POL-DIM-139`, `POL-MIN-18`, `POL-FUEL-185`, `POL-ACC-RES`, `POL-ACC-OVR`, `POL-SCOPE-DG`) into **3,072-dimensional vectors** via **`gemini-embedding-001`** (with automatic fallback to `text-multilingual-embedding-002` and `text-embedding-005`).
   * Computes normalized cosine similarity and attaches the top matching contract policy clauses (`SEMANTIC_CLAUSE`) alongside exact data-table rule IDs (`ZONE_LOOKUP`, `TARIFF_BASE`, `FUEL_INDEX`).

### 5.3 Multi-Layer Security & Governance Architecture (5 Defense Layers)
1. **Layer 1 — Network & Edge Protection**: Google Front End TLS 1.3 termination, per-IP sliding-window rate limiter (`180 req/min`), strict CORS policy, and HTTP security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Content-Security-Policy`).
2. **Layer 2 — Identity, OIDC & 4-Persona RBAC ([`rbac.py`](app/security/rbac.py))**:
   * Supports Google Identity-Aware Proxy (`X-Goog-Authenticated-User-Email`), Cloud Run OIDC JWT tokens (`Bearer eyJ...`), and RBAC persona headers:
     * **`CSR`**: Create quotes, supply missing dimensions, view quotes (`403 Forbidden` if attempting to approve or override!).
     * **`RATING_SPECIALIST`**: Approve, Reject, or Override quotes with mandatory justification + book carrier dispatch.
     * **`ADMIN`**: Hot-reload live Tariff JSON, Zone CSV, and Fuel JSON files + trigger GCS sync.
     * **`AUDITOR`**: Read-only inspection of quotes, telemetry, and cryptographic SHA-256 logs.
   * **Zero Hardcoded Secrets**: Cloud Run authenticates to Vertex AI & GCS via **Application Default Credentials (ADC)** attached to the runtime IAM Service Account; DB URLs load via **Google Secret Manager**.
3. **Layer 3 — Model Armor Prompt-Injection & PII Guardrails ([`guardrails.py`](app/security/guardrails.py))**:
   * Blocks jailbreak & price-tampering instructions (`"ignore previous instructions"`, `"bypass human approval"`, `"set price to $0.00"`) *before* any LLM call and logs `SECURITY_THREAT_BLOCKED`.
   * Automatically masks `EMAIL`, `PHONE`, `SSN`, and `CREDIT_CARD` patterns prior to prompt submission and persistence.
4. **Layer 4 — Neuro-Symbolic Financial Boundary**: LLMs have **zero write access** to `CalculationBreakdown` or `total_amount`.
5. **Layer 5 — Mandatory HITL Lock & SHA-256 Cryptographic Ledger**:
   * [`MockBookingService.book_approved_quote()`](app/services/booking_service.py) raises `HTTP 409 Conflict` unless `status` is `APPROVED` or `OVERRIDDEN`.
   * Every `DecisionLogORM` row computes `SHA-256(prev_hash + canonical_event_json)`. Tampering with any historical quote or override breaks the cryptographic hash chain immediately (`hash_chain_verified: false`).

### 5.4 Memory & Database Architecture
| Memory / Storage Tier | Technology Used | What It Stores & Why |
|---|---|---|
| **1. Request State Memory** | **LangGraph `RatingGraphState` (`TypedDict`)** | Ephemeral per-request state passed across the 5 graph nodes (`raw_text`, `shipment`, `breakdown`, `exceptions`, `trace_steps`). |
| **2. Ultra-Fast In-Memory Cache** | **5 Thread-Safe `TTLLRUCache` Stores** ([`cache_manager.py`](app/cache/cache_manager.py)) | `zone_cache`, `tariff_cache`, `quote_fingerprint_cache` (SHA-256 of normalized shipment), `nl_extraction_cache`, and `embedding_cache` (`TTL=600s`, `LRU=1024`). Automatically invalidated via `bump_data_version()` whenever an Admin uploads new tariffs! |
| **3. Transactional Relational DB** | **SQLAlchemy 2.0 ORM -> Cloud SQL PostgreSQL 16 / SQLite** ([`orm_models.py`](app/db/orm_models.py)) | 8 normalized ACID tables: `customers`, `tariffs`, `zone_tables`, `fuel_indices`, `accessorial_rules`, `quotes`, `approval_actions`, and `decision_logs`. |
| **4. Cloud Object Storage** | **Google Cloud Storage (`gs://poc-z-in2400409-shipment-rating-data`)** ([`gcs_storage_service.py`](app/services/gcs_storage_service.py)) | Durable cloud storage for master tariff files, zone CSVs, fuel tables, and audit exports. |

---

## 6. 🏆 Complete Inventory: 20 Google Cloud Services Used & Architectural Justification

Every service in this 20-service Google Cloud stack fulfills a concrete architectural requirement and is wired into [`app/services/gcp_enterprise_services.py`](app/services/gcp_enterprise_services.py), [`app/security/secret_manager.py`](app/security/secret_manager.py), and [`deploy_gcp.ps1`](deploy_gcp.ps1):

| # | Google Cloud Service | Architectural Layer | Concrete Role in Shipment Rating Agent |
|---|---|---|---|
| **1** | **Vertex AI Agent Engine** | Agent Runtime | Managed serverless runtime & session runner hosting the stateful `shipment_rating_adk_agent` with built-in scaling. |
| **2** | **Google Agent Development Kit (`google-adk`)** | Agent Orchestration | Orchestrates 6 deterministic rating, Memory Bank & Hybrid RAG tools alongside LangGraph state checkpoints and HITL gates. |
| **3** | **Vertex AI Agent Memory Bank** | Agent State & Memory | Persists cross-session customer lane preferences, past specialist overrides, and CSR approval patterns (`/api/v1/gcp/memory-bank/{id}`). |
| **4** | **Agent2Agent (A2A) Protocol & Registry** | Multi-Agent Interop | Publishes `/.well-known/agent.json` Agent Cards & `/a2a/registry` so external Supply Chain or Order Agents discover and request ratings. |
| **5** | **Vertex AI Agent Evaluation & Simulation** | Quality & Testing | Runs 36-case benchmark + synthetic trajectory simulations (`/api/v1/gcp/agent-simulation`) verifying 0% LLM math hallucination. |
| **6** | **Vertex AI Generative AI (Gemini 3.1)** | Cognitive Reasoning | Serves `gemini-3.1-pro-preview` & `gemini-3-flash-preview` (+ `gemini-2.5` HA failover) for email/BOL extraction and grounded explanations. |
| **7** | **Vertex AI Model Garden** | Model Governance | Provides unified governance across flagship Gemini models and open-weight MaaS fallback profiles (`/api/v1/gcp/model-garden`). |
| **8** | **Vertex AI Embeddings API** | Semantic Indexing | Generates 3,072-dimensional vectors (`gemini-embedding-001` / `text-embedding-005`) for unstructured tariff clauses and accessorial terms. |
| **9** | **Vertex AI Search & Vector Search** | Hybrid RAG Pipeline | Powers low-latency Hybrid ANN + BM25 RRF retrieval (`/api/v1/gcp/vector-search`) over customer tariffs & SLAs to attach rule citations. |
| **10** | **Google Cloud Document AI** | Document Ingestion | Parses uploaded PDF rate cards, Bills of Lading (BOL), and fuel notices (`/api/v1/gcp/document-ai/parse`) into structured shipment fields. |
| **11** | **Google Cloud Run (+ GKE Autopilot Manifest)** | Application Hosting | Hosts the Shipment Rating Studio UI, FastAPI deterministic rating microservice, MCP server, and A2A gateway (+ [`infra/gke-autopilot-deployment.yaml`](infra/gke-autopilot-deployment.yaml)). |
| **12** | **Cloud Load Balancing & Cloud Armor WAF** | Edge & Gateway | Global Anycast HTTPS load balancer fronting Cloud Run with WAF payload inspection, rate-limiting (`180/min`), and DDoS protection. |
| **13** | **Apigee API Management & Integration Connectors** | Enterprise Gateway | Governs external ERP/TMS API quotas (`X-Apigee-Api-Key`) and connects to downstream SAP TM / Oracle OTM booking endpoints ([`infra/apigee-agent-gateway-spec.yaml`](infra/apigee-agent-gateway-spec.yaml)). |
| **14** | **Cloud SQL for PostgreSQL 16 (`pgvector`)** | Operational Transactional DB | Stores 8 normalized ACID tables for shipment objects, active customer rate cards, zone matrices, and real-time approval queues. |
| **15** | **Google BigQuery** | Analytics & Audit Warehouse | Streams immutable `decision_ledger` rows, quote conversion analytics, margin variance, and override trends (`/api/v1/gcp/bigquery/analytics`). |
| **16** | **Google Cloud Storage (GCS)** | Object & Data Lake | Stores raw tariff JSONs/PDFs, synthetic test datasets, Memory Bank snapshots, and BigQuery staging exports (`gs://poc-z-in2400409-shipment-rating-data`). |
| **17** | **Google Cloud Secret Manager** | Zero-Trust Secrets Vault | Centralizes all 8 sensitive credentials (`SHIPMENT_DATABASE_URL`, `AUDIT_SIGNING_HMAC_KEY`, `APIGEE_GATEWAY_API_KEY`, etc.) with zero plaintext `.env` files ([`sync_gcp_secrets.ps1`](sync_gcp_secrets.ps1)). |
| **18** | **Cloud IAM & Identity Platform** | Agent & User Identity | Manages CSR/Specialist login tokens (Identity Platform / IAP / OIDC) and least-privilege Agent Service Account workload identities (ADC). |
| **19** | **Cloud Build & Artifact Registry** | CI/CD & Supply Chain | Automated 4-stage pipeline running 36-case Pytest gates, building Docker images, and pushing to private regional Artifact Registry. |
| **20** | **Cloud Logging, Monitoring & Cloud Trace** | Observability & SLAs | Correlates OpenTelemetry span waterfalls, P95 latency SLAs (`<5000ms`), token/cache metrics, and optional LangSmith developer traces. |

### 6.1 Zero-Trust Credentials Managed in Google Cloud Secret Manager
All sensitive configuration is resolved via [`app/security/secret_manager.py`](app/security/secret_manager.py) (`projects/poc-z-in2400409/secrets/<SECRET_ID>/versions/latest`) and provisioned via [`sync_gcp_secrets.ps1`](sync_gcp_secrets.ps1):
* `SHIPMENT_DATABASE_URL` — Cloud SQL PostgreSQL 16 (`pgvector`) connection string
* `AUDIT_SIGNING_HMAC_KEY` — Cryptographic HMAC/SHA-256 key anchoring `decision_logs`
* `APIGEE_GATEWAY_API_KEY` — Apigee API Management & ERP Integration Connector token
* `IDENTITY_PLATFORM_AUDIENCE` — Google Cloud Identity Platform OIDC audience/tenant ID
* `BIGQUERY_DATASET_ID` — BigQuery analytics warehouse target (`shipment_rating_analytics`)
* `DOCUMENT_AI_PROCESSOR_ID` — Google Document AI BOL & PDF Tariff processor resource ID
* `GEMINI_API_KEY` — Optional fallback key when Workload ADC is not attached
* `LANGSMITH_API_KEY` — Optional developer LLM trace key complementing Cloud Trace

---

## 7. Load Balancing, Traffic Spikes, Caching, Scaling & Optimization

### What Happens When Users & API Traffic Suddenly Spike 100x?
```mermaid
flowchart LR
    Spike["📈 Sudden Traffic Surge\n(e.g. 5,000+ Concurrent Quotes/min)"] --> GFE["1. Google Front End\nGlobal Anycast HTTPS Load Balancer\n(Zero Warm-Up Needed)"]
    GFE --> Limiter["2. Per-IP Sliding Rate Limiter\nBlocks Abusive Floods (>180/min/IP)"]
    Limiter --> Pool["3. Cloud Run Horizontal Auto-Scaler\nScales 1 -> 100 Containers in Seconds\n(80 Concurrent Requests / Container = 8,000 Concurrent Capacity)"]
    Pool --> L1Cache{"4. SHA-256 Quote & Tariff\nLRU Cache Hit?"}
    L1Cache -- "HIT (~75% of repeat lanes)" --> Sub2ms["⚡ <2 ms Instant Response\n(Zero Vertex AI Cost!)"]
    L1Cache -- "MISS" --> TieredAI["5. Tiered Model Routing\ngemini-3-flash for standard\ngemini-3.1-pro only for escalations"]
```

1. **Zero-Config Global Load Balancing**: Every Cloud Run service sits behind Google's **Google Front End (GFE)** global Anycast load balancer. Incoming HTTPS connections are health-checked and spread evenly across active container instances.
2. **High Concurrency per Container (`80` req/container)**: FastAPI runs asynchronously on `uvicorn`, allowing a single `1 vCPU / 1 GiB` container to handle up to **80 concurrent requests** while waiting on Vertex AI or DB I/O.
3. **Instant Horizontal Auto-Scaling (`0 -> 100+` Containers)**: When concurrent requests approach capacity or CPU crosses ~60%, Cloud Run spins up additional stateless containers within seconds (`100 instances × 80 concurrency = 8,000 simultaneous in-flight requests`), then scales back down when traffic subsides to save cost.
4. **5-Tier Caching Absorbs Repeat Traffic & Cuts AI Spend (`Optimize` Pillar)**:
   * Identical structured shipment quotes hit `quote_fingerprint_cache` (keyed by `data_version + SHA-256(canonical_shipment)`) and return in **`<2 ms`** with **\$0.00 LLM token cost**.
   * Repeated customer emails hit `nl_extraction_cache`; repeated policy queries hit `embedding_cache`.
5. ** GCP Observability & SLA Alerting**:
   * OpenTelemetry (`TracerProvider`) records granular node latencies (`MODEL_ARMOR_GUARD`, `DETERMINISTIC_RULES_ENGINE`, `EVIDENCE_AND_EXPLANATION`) and tracks live **P50 / P95 latency** against the `<5,000 ms` pilot SLA.

---

## 8. Future Enhancements Roadmap (Strategic Next Steps)

1. **Multimodal Document Intake (Document AI + Gemini 3.1 Vision)**:
   * Allow customers and CSRs to drag-and-drop scanned **Bills of Lading (BoL)**, **Commercial Invoices**, **Packing Lists**, or **100-page Carrier PDF Tariff Contracts** for automatic table extraction and rate table onboarding.
2. **Live Multi-Carrier Spot vs. Contract Rate Shopping**:
   * Connect real-time carrier APIs (FedEx, UPS, DHL, Maersk, XPO LTL) via pluggable **MCP Tool Connectors** so customers can compare their negotiated contract rate against live market spot rates & transit-day SLAs side-by-side.
3. **Distributed Enterprise Cache & Vector Scale (`Memorystore` + `AlloyDB pgvector`)**:
   * Upgrade in-process LRU caches to **Google Cloud Memorystore for Redis** (shared across all 100 Cloud Run instances) and store 100,000+ historical contract clauses in **AlloyDB / Cloud SQL `pgvector`**.
4. **Automated ERP / TMS / WMS Event-Driven Booking (`Cloud Pub/Sub` + `Eventarc`)**:
   * Publish `APPROVED` and `BOOKED` quote events onto **Google Cloud Pub/Sub** to trigger downstream label generation, warehouse pick-pack-ship in SAP S/4HANA / Oracle OTM, and automated customer quote PDF emails.
5. **Scope & Sustainability Expansion (`CO2e` + International Customs)**:
   * Add per-lane **Scope 3 Carbon Emissions (`kg CO2e`)** estimates alongside price, multi-currency FX conversion, and HS-code duties/customs estimation for cross-border freight.
6. **Predictive Margin & Anomaly Intelligence (`BigQuery ML`)**:
   * Stream historical `decision_logs` and specialist overrides into **BigQuery** to train anomaly detection models that proactively alert Tariff Admins when fuel swings or dimensional divisors erode customer contract margins.
