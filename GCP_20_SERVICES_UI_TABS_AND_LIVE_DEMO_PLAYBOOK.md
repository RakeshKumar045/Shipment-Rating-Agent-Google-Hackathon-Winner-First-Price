# Shipment Rating Studio — 20 GCP Services, 5 UI Tabs & Complete Live Demo Playbook

**Project**: Shipment Rating Studio (`Shipment Rating Agent` — Team TTLH)  
**GCP Project ID**: `poc-z-in2400409` (Project Number: `828994036889` · Region: `us-central1`)  
**Live GCP Production URL**: https://shipment-rating-agent-828994036889.us-central1.run.app/  
**Local Dev URL**: http://127.0.0.1:8080/

---

## 1. Shipping & Logistics Quick Crash Course (For Giving a Confident Demo with Zero Prior Domain Knowledge)

If a judge or manager asks about shipping concepts during your demo, these **7 simple everyday explanations** cover 100% of the domain:

1. **What is "Shipment Rating"?**
   * Before a company books a FedEx/UPS/freight truck, it must calculate the exact contract price ("rating" the shipment). Doing this manually across PDF rate cards, zip-code charts, discounts, and weekly fuel tables takes **8–12 minutes per quote** and causes billing errors. Our agent does it in **under 1.5 seconds with \$0.00 math error**.
2. **What is a "Shipping Zone" (`Zone 2` to `Zone 8`)?**
   * Just like metro train zones, carriers group 5-digit postal codes by their first 3 digits (`10001` -> `100`). Short distance (`10001` New York to `60601` Chicago) is **`Zone 2`** (cheaper). Coast-to-coast (`10001` New York to `94105` San Francisco) is **`Zone 8`** (higher rate).
3. **Actual Weight vs. Dimensional Weight (`Dim Weight = L × W × H ÷ 139`)**:
   * Imagine shipping a **huge box of pillows**—it only weighs `10 lbs` on a scale, but it fills space in the truck that could hold `50 lbs` of books!
   * Carriers divide `Length × Width × Height` by `139`. They compare **Actual Weight** vs. **Dimensional Weight**, take whichever is **larger**, and round **UP** to the next whole pound (**Billable Weight**).
4. **Customer Tariff, Weight Breaks, Discount & Minimum Charge Floor (`$18.00`)**:
   * Every B2B customer (e.g., `CUST-001` Acme Retail) has a negotiated contract (**Tariff V3**) with price brackets by weight (**Weight Breaks**, e.g., `20.01–50 lbs` in `Zone 2` = `$42.00`), a **`5%` contract discount**, and a **`$18.00` Minimum Charge Floor** (meaning even for a tiny 2-lb box, the discounted base rate can never drop below `$18.00`).
5. **Fuel Surcharge (`18.5%`)**:
   * Diesel/jet fuel prices change weekly (`FUEL-2025-W01 = 18.5%`). Importantly, the `18.5%` fuel fee applies **only to the adjusted base transport rate**—never onto flat add-on fees.
6. **Accessorials (Service Add-ons)**:
   * Extra flat fees for special handling: **Residential Home Delivery (`+$5.00`)** or **Oversize Cargo over 30 inches (`+$15.00`)**.
7. **Why "Rules Calculate; AI Assists" + Mandatory Human-in-the-Loop (HITL)?**
   * Standard AI chatbots hallucinate math and silently guess missing box heights. In our system:
     * **Gemini 3.1 AI** reads messy emails/BOL PDFs and writes clear customer explanations.
     * **Deterministic Python Rules** perform 100% of the pricing math (`$0.00` variance).
     * **Rating Specialist (HITL)** must click **Approve** (or **Override** with an audit reason) before the **Book Carrier** button unlocks!

---

## 2. All 20 Google Cloud Services Used — What Each Does, Why We Use It & Direct URLs

### 2.1 Detailed Breakdown (What & Why) + Direct GCP Console & Live App URLs

| # | Google Cloud Service | What It Does in Our Project | Why We Chose It (Judge Justification) | Direct GCP Console / Live Verification URL |
|---|---|---|---|---|
| **1** | **Vertex AI Agent Engine** | Managed serverless runtime & session runner hosting `shipment_rating_adk_agent`. | Eliminates custom session state plumbing and scales stateful agent sessions natively on GCP. | • Console: https://console.cloud.google.com/vertex-ai/agents?project=poc-z-in2400409<br>• Live API: https://shipment-rating-agent-828994036889.us-central1.run.app/api/v1/adk/info |
| **2** | **Google Agent Development Kit (`google-adk`)** | Google's official Python agent SDK wrapping our **6 deterministic tools** (zone, tariff, rating math, audit ledger, Memory Bank, Hybrid RAG). | Enforces strict tool-calling boundaries so the LLM never performs pricing arithmetic itself. | • Docs: https://google.github.io/adk-docs/<br>• Live API: https://shipment-rating-agent-828994036889.us-central1.run.app/api/v1/adk/info |
| **3** | **Vertex AI Agent Memory Bank** | Remembers customer shipping habits across sessions (frequent postal lanes, preferred service levels, and past specialist fee waivers). | Gives CSRs and specialists instant historical context for repeat B2B accounts (`CUST-001`). | • Console: https://console.cloud.google.com/vertex-ai?project=poc-z-in2400409<br>• Live API: https://shipment-rating-agent-828994036889.us-central1.run.app/api/v1/gcp/memory-bank/CUST-001 |
| **4** | **Agent2Agent (A2A) Protocol & Agent Registry** | Publishes a standard Agent Card (`/.well-known/agent.json`) and Registry (`/a2a/registry`) and accepts tasks at `/a2a/tasks/send`. | Allows external Order Management or ERP AI Agents to discover and request freight ratings automatically. | • Card: https://shipment-rating-agent-828994036889.us-central1.run.app/.well-known/agent.json<br>• Registry: https://shipment-rating-agent-828994036889.us-central1.run.app/a2a/registry |
| **5** | **Vertex AI Agent Evaluation & Simulation** | Runs automated 36-case benchmarks + synthetic multi-step trajectory & adversarial attack simulations. | Mathematically proves **100% accuracy (`0%` math hallucination)** before every deployment. | • Console: https://console.cloud.google.com/vertex-ai/evaluations?project=poc-z-in2400409<br>• Live API: https://shipment-rating-agent-828994036889.us-central1.run.app/api/v1/gcp/agent-simulation |
| **6** | **Vertex AI Generative AI (Gemini 3.1 Pro & 3 Flash)** | `gemini-3-flash-preview` extracts structured JSON from emails; `gemini-3.1-pro-preview` handles complex escalations & customer explanations. | Combines sub-second extraction speed with flagship reasoning and automatic regional `gemini-2.5` HA failover. | • Console: https://console.cloud.google.com/vertex-ai/studio?project=poc-z-in2400409 |
| **7** | **Vertex AI Model Garden** | Unified catalog governing Gemini 3.1/3/2.5 models alongside open-weight MaaS fallback models (`Llama 3.3 70B`). | Prevents single-model lock-in and ensures enterprise model governance under one GCP control plane. | • Console: https://console.cloud.google.com/vertex-ai/model-garden?project=poc-z-in2400409<br>• Live API: https://shipment-rating-agent-828994036889.us-central1.run.app/api/v1/gcp/model-garden |
| **8** | **Vertex AI Embeddings API** | Generates **3,072-dimensional** semantic vectors using `gemini-embedding-001` (with fallback to `text-embedding-005`). | Understands shipping contract meaning (e.g., matching *"home drop-off"* to *"Residential Surcharge Clause"*). | • Console: https://console.cloud.google.com/vertex-ai/publishers/google/model-garden/gemini-embedding-001?project=poc-z-in2400409 |
| **9** | **Vertex AI Search & Vector Search** | Hybrid retrieval combining dense `gemini-embedding-001` ANN cosine similarity + BM25 keyword scoring over tariffs & SLAs. | Attaches exact, verifiable contract rule citations to every customer rating so pricing is never a black box. | • Console: https://console.cloud.google.com/gen-app-builder/engines?project=poc-z-in2400409<br>• Live API: https://shipment-rating-agent-828994036889.us-central1.run.app/api/v1/gcp/vector-search |
| **10** | **Google Cloud Document AI** | Parses uploaded Bills of Lading (BOL), PDF tariff rate cards, and shipping memos into structured shipment dimensions & weights. | Eliminates manual typing when customers attach PDF/text shipping manifests instead of typing forms. | • Console: https://console.cloud.google.com/ai/document-ai?project=poc-z-in2400409 |
| **11** | **Google Cloud Run (+ GKE Autopilot Ready)** | Hosts the unified Shipment Rating Studio Web UI, FastAPI backend, LangGraph workflow, MCP server & A2A gateway. | Auto-scales stateless containers `0 -> 100` (`8,000` concurrent requests) with zero server maintenance (+ portable to GKE). | • Console: https://console.cloud.google.com/run/detail/us-central1/shipment-rating-agent/metrics?project=poc-z-in2400409<br>• Live UI: https://shipment-rating-agent-828994036889.us-central1.run.app/ |
| **12** | **Cloud Load Balancing & Cloud Armor WAF** | Global Anycast HTTPS TLS 1.3 load balancing (Google Front End) + edge WAF blocking SQLi/XSS + `180 req/min` IP rate shield. | Absorbs sudden global traffic surges and blocks malicious payloads before they reach AI or DB layers. | • Console: https://console.cloud.google.com/net-security/securitypolicies/list?project=poc-z-in2400409 |
| **13** | **Apigee API Management & Integration Connectors** | Enforces enterprise API keys (`X-Apigee-Api-Key`), rate quotas, and formats SAP TM / Oracle OTM carrier booking payloads. | Provides governed B2B API management when external ERPs and carrier systems integrate at scale. | • Console: https://console.cloud.google.com/apigee?project=poc-z-in2400409 |
| **14** | **Cloud SQL for PostgreSQL 16 (`pgvector`)** | Transactional ACID relational database storing 8 normalized tables (`customers`, `tariffs`, `zones`, `quotes`, `decision_logs`, etc.). | Guarantees financial ACID consistency across concurrent CSRs and Rating Specialists (with embedded SQLite fallback for local dev). | • Console: https://console.cloud.google.com/sql/instances?project=poc-z-in2400409 |
| **15** | **Google BigQuery** | Streams immutable `decision_ledger` events, customer revenue rollups, zone distributions & override analytics. | Separates heavy executive BI & margin reporting from fast operational quote transactions. | • Console: https://console.cloud.google.com/bigquery?project=poc-z-in2400409<br>• Live API: https://shipment-rating-agent-828994036889.us-central1.run.app/api/v1/gcp/bigquery/analytics |
| **16** | **Google Cloud Storage (GCS)** | Cloud bucket (`gs://poc-z-in2400409-shipment-rating-data`) storing master tariff JSONs, zone CSVs, fuel indices & Memory Bank snapshots. | Durable, version-friendly cloud object lake for hot-reloaded rate files and audit exports. | • Console: https://console.cloud.google.com/storage/browser/poc-z-in2400409-shipment-rating-data?project=poc-z-in2400409 |
| **17** | **Google Cloud Secret Manager** | Centralizes **8 sensitive credentials** (`SHIPMENT_DATABASE_URL`, `AUDIT_SIGNING_HMAC_KEY`, `APIGEE_GATEWAY_API_KEY`, etc.). | Enforces **Zero-Trust security**—zero plaintext passwords or API keys stored in code or `.env` files. | • Console: https://console.cloud.google.com/security/secret-manager?project=poc-z-in2400409<br>• Live API: https://shipment-rating-agent-828994036889.us-central1.run.app/api/v1/gcp/secret-manager/status |
| **18** | **Cloud IAM & Identity Platform** | Verifies Identity Platform JWTs, Cloud IAP, Google OIDC tokens & Service Account ADC across 4 RBAC roles (`CSR`, `RATING_SPECIALIST`, `ADMIN`, `AUDITOR`). | Prevents unauthorized users or CSRs from self-approving quotes or modifying tariff tables (`403 Forbidden`). | • IAM: https://console.cloud.google.com/iam-admin/iam?project=poc-z-in2400409<br>• Identity Platform: https://console.cloud.google.com/customer-identity?project=poc-z-in2400409 |
| **19** | **Cloud Build & Artifact Registry** | Runs automated 4-stage CI/CD on `master` merges (`Pytest 36-Case Gate -> Docker Build -> Artifact Registry Push -> Cloud Run Deploy`). | Guarantees broken pricing code can **never** reach production if even 1 of the 36 test scenarios drifts by \$0.01. | • Builds: https://console.cloud.google.com/cloud-build/builds?project=poc-z-in2400409<br>• Registry: https://console.cloud.google.com/artifacts/docker/poc-z-in2400409/us-central1/shipment-rating?project=poc-z-in2400409 |
| **20** | **Cloud Logging, Cloud Monitoring & Cloud Trace** | Captures structured JSON logs linked to `projects/poc-z-in2400409/traces/<TRACE_ID>`, OpenTelemetry spans, and P50/P95 latency SLAs (`<5000ms`). | Gives SREs and auditors end-to-end millisecond visibility into every AI call, cache hit, and rule step. | • Logs: https://console.cloud.google.com/logs/query?project=poc-z-in2400409<br>• Trace: https://console.cloud.google.com/traces/list?project=poc-z-in2400409<br>• Monitoring: https://console.cloud.google.com/monitoring?project=poc-z-in2400409 |

---

## 3. Detailed Guide to All 5 UI Tabs + Realistic Live Examples for Every Tab

### Top Header Bar (Always Visible)
* **Center**: **`Shipment Rating Studio`** — *Enterprise Freight & Parcel Rating Management*
* **Top-Right (`User Role` Switcher)**: Lets you switch personas live during your demo to prove RBAC security:
  1. `Rating Specialist (Approve / Override)` — Can rate, approve, reject, override fees, and book carriers.
  2. `Customer Service Rep (Rate / Fix Input)` — Can rate and fix missing dimensions, **but is blocked (`403 Forbidden`) if they try to approve a quote!**
  3. `Tariff Administrator (Hot-Reload Rates)` — Unlocks live Tariff/Zone/Fuel file uploads in Tab 4.
  4. `Compliance Auditor (Audit Ledger)` — Read-only compliance verification across queues and SHA-256 logs.

---

### TAB 1: `Customer Rating Studio & HITL` *(Customer Quote Studio & HITL)*

#### What This Tab Does
This is the primary **front-office workspace** where CSRs, customers, and Rating Specialists create freight ratings, inspect transparent cost breakdowns, fix missing package data, and execute **Mandatory Human-in-the-Loop (HITL)** sign-off before carrier dispatch.

* **Top 4 Hero Value Cards**: Highlights Instant Rating, Smart AI Co-Pilot, 100% Zero-Variance Guarantee (`$0.00` drift), and Enterprise Governance.
* **Quick Customer & Demo Scenarios Bar**: 6 one-click buttons (`Residential Parcel $52.28`, `Missing Height Recovery`, `Oversize Cargo Review $115.69`, `Min Charge Floor $21.33`, `Conflicting Tariffs`, and `Model Armor Attack Test`) so you can demonstrate every edge case in 1 second without typing!
* **Left Card (`Build Your Shipment Rating`)**:
  * **Mode 1 — `📦 Form Builder`**: Structured inputs for Shipment ID, Customer Account (`CUST-001`..`CUST-999`), Origin/Destination Zip, Service Level, Commodity, Units (`in/lb` or `cm/kg`), Residential/Oversize add-on cards, and multi-carton rows (`+ Add Carton`).
  * **Mode 2 — `✨ AI Email Intake`**: Dropdown of realistic customer emails + **📄 Google Document AI BOL/PDF Parser** + free-text email box powered by **Gemini 3 Flash + Model Armor**.
* **Right Card (`Customer Rating Summary, Visualizers & HITL`)**:
  * **Dark Price Banner**: Displays Quote ID (`QTE-...`), Tariff Version (`V3`), status badge (`PENDING_APPROVAL`), `⚡ CACHE HIT (<2ms)` pill on repeat requests, and exact USD Total.
  * **Visual Route Corridor Strip**: Origin Zip ➔ Zone Badge ➔ Destination Zip + Actual vs. Dimensional vs. Billable Weight comparison.
  * **Proportional Cost Breakdown Bar & Charge Table**: Color-coded bar + exact math formula per charge line (`BASE_RATE`, `DISCOUNT`, `FUEL_SURCHARGE`, `RESIDENTIAL_DELIVERY`, `OVERSIZE_HANDLING`).
  * **Contract & Policy Citations**: Exact Rule IDs + **Hybrid Vector Search (`gemini-embedding-001`)** contract clauses.
  * **Mandatory HITL Panel**: `✅ Approve Quote`, `✏️ Commercial Override` (with mandatory justification), `✖ Reject Quote`, and `🔒 Approve First to Book Carrier` (which unlocks to `🚚 Book Approved Shipment` only after specialist approval!).

#### Realistic Example Walkthrough in Tab 1 (Try This Live!)
> **Example A — Custom E-Commerce Shipment (Dallas `10001` ➔ Chicago `60601`)**:
> 1. In `📦 Form Builder`, keep Customer `CUST-001`, Origin `10001`, Destination `60601`, check **🏠 Residential Delivery (`+$5`)**, enter 1 carton `24 × 18 × 16 in`, `42 lb`, and click **Calculate Instant Verified Rating**.
> 2. **What happens**:
>    * Zone lookup `100 -> 606` = **`Zone 2`**.
>    * Dim Weight = `(24 × 18 × 16) / 139 = 49.73 lb` (> `42 lb` actual) ➔ rounded up to **`50 lb` Billable Weight**.
>    * Zone 2 (`20–50 lb` bracket) = `$42.00` base ➔ minus `5%` discount = `$39.90` (above `$18.00` floor) ➔ plus `18.5%` fuel (`$7.38`) ➔ plus `$5.00` Residential = **`$52.28`**, status **`PENDING_APPROVAL`**.
> 3. Notice the **Book Carrier** button is **locked (`🔒`)**. Switch `User Role` to **`CSR`** and click **Approve** — you immediately get a red toast **`Access denied: role 'CSR' is not in permitted roles`**!
> 4. Switch `User Role` back to **`Rating Specialist`**, click **`✅ Approve Quote`** ➔ status turns **`APPROVED`** ➔ click **`🚚 Book Approved Shipment`** ➔ Carrier Booking **`BKG-8F3A12C4`** is confirmed!
>
> **Example B — Messy Customer Email with Missing Box Height**:
> 1. Click **`✨ AI Email Intake`** and type: *"Hi team, please quote 1 box from 10001 to 94105, length 36 in, width 20 in, weight 30 lbs, residential delivery. Warehouse hasn't measured the height yet."*
> 2. Click **Extract with Gemini 3 & Calculate Rating**.
> 3. Instead of guessing a fake height, the agent halts at **`MISSING_DATA`** (`Total: —`) and opens a yellow **1-Click Missing Data Recovery** box. Enter `20` inches and click **Re-Rate** ➔ instantly calculates **`$115.69`** and flags **`HUMAN_REVIEW_REQUIRED`** because `36 in > 30 in` oversize!

---

### TAB 2: `Approval Queue 18`

#### What This Tab Does (And What the Badge Number `18` Means!)
* The badge number (e.g., **`18`**) is a **live real-time counter** showing the total number of rated customer shipments currently stored in the operational database (`Cloud SQL / SQLite`) across all lifecycle stages.
* Acts as the **Operations Control Tower** for Rating Managers and CSRs:
  * Filter dropdown lets you isolate `PENDING_APPROVAL`, `HUMAN_REVIEW_REQUIRED` (oversize/hazmat/high-value exceptions), `MISSING_DATA` (waiting on customer measurements), `APPROVED`, `OVERRIDDEN`, or `BOOKED`.
  * **Columns**: `Quote ID`, `Shipment`, `Customer`, `Zone / Billable Wt`, `Status`, `Review Tier` (`✅ Standard` vs. `⚠️ Specialist`), `Total (USD)`, and **`Inspect →`**.

#### Realistic Example Walkthrough in Tab 2
> **Example — Clearing Specialist Escalations in Morning Triage**:
> 1. Click **Tab 2 (`Approval Queue 18`)**. You see all 18 historical and newly rated shipments (such as `SHP-1001`, `SHP-1002`, `SHP-1003`, batch items, and A2A agent requests).
> 2. Select **`HUMAN_REVIEW_REQUIRED`** in the top-right status filter. Now only high-risk quotes (like `SHP-1003` with `⚠️ Specialist` review tier at `$115.69` due to oversize length `36 in`, or `SHP-CONFLICT-01` for `CUST-004`) appear.
> 3. Click **`Inspect →`** on `SHP-1003`. The UI jumps straight back to **Tab 1** with `SHP-1003` loaded, where the Rating Specialist clicks **`✏️ Commercial Override`**, sets `oversize_charge = $0.00` with reason *"Q4 strategic customer oversize waiver"*, reducing the total from `$115.69` to **`$100.69`** (`OVERRIDDEN`).

---

### TAB 3: `SHA-256 Decision Ledger`

#### What This Tab Does
This is your **Financial & Compliance Audit Vault** designed for internal audit, SOX compliance, and dispute resolution.
* Every single action (`QUOTE_WORKFLOW_EXECUTED`, `QUOTE_CALCULATED_FROM_CACHE`, `HUMAN_APPROVED`, `HUMAN_OVERRIDDEN`, `CARRIER_BOOKED`) creates an **immutable ledger row**.
* **How SHA-256 Hash-Chaining Works (Plain English)**: Every row's cryptographic fingerprint (`record_hash`) is calculated from **`previous_row_hash + current_event_details`**. If anyone ever secretly edited a database price or deleted an override record, the hash chain would break and the green badge **`🔒 SHA-256 CHAIN VERIFIED INTACT`** would immediately turn red (`⚠️ CHAIN TAMPER DETECTED`)!
* Also streams in real time to **Google BigQuery (`decision_ledger`)**.

#### Realistic Example Walkthrough in Tab 3
> **Example — Auditing a Price Override for Compliance**:
> 1. Click **Tab 3 (`SHA-256 Decision Ledger`)** and click **`🔄 Verify & Refresh`**.
> 2. The backend recomputes every SHA-256 hash across the ledger and confirms **`🔒 SHA-256 CHAIN VERIFIED INTACT`**.
> 3. Look at the rows for `SHP-1003`:
>    * **Row 1**: `csr@ttlh-logistics.com` (`CSR`) ➔ `QUOTE_WORKFLOW_EXECUTED` (`RECEIVED → PENDING_APPROVAL`), Rules: `ZONE-100-941, RATE-W20-50, DISC-CUST001-5PCT, FUEL-2025-W01, ACC-RES-001, ACC-OVR-001`, Hash: `9f4c2a81d03e7b12ab…`
>    * **Row 2**: `rating_specialist@ttlh-logistics.com` (`RATING_SPECIALIST`) ➔ `HUMAN_OVERRIDDEN` (`PENDING_APPROVAL → OVERRIDDEN`), Rules: `+ HUMAN-OVERRIDE-POLICY`, Hash: `3d81e77b9a04c611fe…` (chained directly to `9f4c2a81…`!).
>    * **Row 3**: `rating_specialist@ttlh-logistics.com` ➔ `CARRIER_BOOKED` (`OVERRIDDEN → BOOKED`).

---

### TAB 4: `Live Benchmark & Tariff Upload`

#### What This Tab Does
Built specifically for **Tariff Administrators** and **Live Hackathon Evaluators** to test accuracy and dynamic rate changes in real time without restarting servers or changing code:
* **Left Panel (`🎯 Automated 36-Scenario Accuracy Benchmark`)**:
  * Runs all **36 test cases** (`12 Standard + 12 Extended + 4 Invalid Input Guards + 8 Unstructured Natural-Language Emails`) in ~1.5 seconds and proves **100.0% First-Pass Accuracy** (`36/36`), **\$0.00 Max Price Variance**, Avg Latency (`~45 ms`), and **~90.6% Rating Time Reduction** vs. manual operations.
* **Right Panel Top (`📂 1. Hot-Reload Reference Rates — ADMIN Role`)**:
  * Upload new `Tariff JSON`, `Zone CSV`, or `Fuel JSON` files live! Automatically bumps the `data_version_tag` (`v1 -> v2`) and **flushes all 5 LRU caches** so the very next quote uses the new rates immediately. Includes **`↺ Reset Default Seed Dataset`** to restore baseline rates in 1 click.
* **Right Panel Bottom (`🚀 2. Real-Time Multi-Shipment Batch API`)**:
  * Paste an array of 1 to 100 unseen JSON shipments (for example, if a hackathon judge hands you a surprise test file!) and rate the entire batch in one click.

#### Realistic Example Walkthrough in Tab 4
> **Example — Live Fuel Price Spike from `18.5%` to `24.4%` (`ADMIN` Hot-Reload)**:
> 1. Click **`▶ Run 36-Case Benchmark`** on the left ➔ watch **36/36 PASS (`100%`, `$0.00` variance)** populate live!
> 2. Switch top-right `User Role` to **`Tariff Administrator (Hot-Reload Rates)`**.
> 3. Under `⛽ Fuel JSON`, choose `data/sample_custom_fuel_upload_24_4.json` (`fuel_percentage: 24.4%`) and click **`Upload`**.
> 4. Toast confirms: *`Uploaded fuel -> Data Version v2-... (caches invalidated)`*.
> 5. Now click **`⚡ Rate Batch Shipments`** right below (for `10001 -> 60601`, `20x16x12 in`, `25 lb`, Residential): the shipment is immediately rated using the new **`24.4%` fuel index**!
> 6. Click **`↺ Reset Default Seed Dataset`** to restore the baseline `18.5%` dataset cleanly.

---

### TAB 5: `Platform Governance & Integrations`

#### What This Tab Does
This is the **Cloud Architect, SRE & Multi-Agent Interoperability Dashboard** showcasing the full **20-Service Google Cloud Stack**:
1. **Top 4 GCP Architecture Pillar Cards**:
   * **1. BUILD**: Vertex AI Agent Engine + Google ADK (`6` tools) + LangGraph + `gemini-3.1-pro-preview` / `gemini-3-flash-preview` + `gemini-embedding-001`.
   * **2. SCALE & CACHING**: Cloud Run + Cloud Load Balancing + Cloud SQL + Live Data Version Tag + **5-Tier Cache Hit Ratio**.
   * **3. GOVERN & SECURITY**: Model Armor blocked attack counter, Zero-LLM-Arithmetic enforcement, HITL approval/override counters, and SHA-256 + BigQuery ledger integrity.
   * **4. OPTIMIZE & CLOUD TRACE**: Total rated/booked counters, **P50 / P95 Latency (`<5000ms` SLA)**, and live MCP + A2A call counters.
2. **Middle Card (`🏆 Complete Inventory: 20 Integrated Google Cloud Services`)**:
   * Displays all **20 GCP services**, their architectural layer, underlying GCP API, concrete role, and live status badge (`ACTIVE` / `LIVE_PRODUCTION` / `LIVE_VERTEX_AI`).
3. **Bottom-Left Card (`📡 OpenTelemetry & Google Cloud Trace Spans`)**:
   * Shows real-time trace IDs, span operations (`langgraph.structured_rating`, `langgraph.nl_rating`), clean attribute chips (`shipment_id: SHP-1001`, `customer_id: CUST-001`), exact millisecond duration, and status.
4. **Bottom-Right Card (`🔌 Live GCP Services, Secret Manager, MCP & A2A Console`)**:
   * 9 interactive buttons to inspect live JSON payloads from **Secret Manager Vault**, **BigQuery Analytics**, **Agent Memory Bank**, **Hybrid Vector Search**, **Model Garden**, **Agent Trajectory Simulation**, **A2A Registry**, and **MCP JSON-RPC 2.0 Tools**!

#### Realistic Example Walkthrough in Tab 5
> **Example — Answering a Judge's Question Live in 10 Seconds**:
> * *Judge asks*: *"How do you store credentials securely and how can another AI agent call your rating engine?"*
> 1. Open **Tab 5 (`Platform Governance & Integrations`)**.
> 2. Click **`🔐 Secret Manager Vault`** ➔ Live JSON shows all **8 managed secrets** (`SHIPMENT_DATABASE_URL`, `AUDIT_SIGNING_HMAC_KEY`, `APIGEE_GATEWAY_API_KEY`, etc.) with `zero_plaintext_env_policy: true` and masked previews (`••••••••••••`).
> 3. Click **`🤝 Send A2A Rating Task`** ➔ Simulates an external `order-intake-orchestrator-agent` sending a natural-language shipping request over the **Google A2A Protocol** (`/a2a/tasks/send`), returning a verified `$52.28` quote artifact while keeping Carrier Booking locked until HITL approval!
> 4. Click **`🧪 Agent Trajectory Sim`** ➔ Runs 3 live synthetic evaluations proving `0.0%` math hallucination, missing-dimension refusal, and prompt-injection defense!

---

## 4. How Many Ways Can a User or System Process Queries? (7 Query Channels)

Users, CSRs, Admins, and external AI systems can submit and process rating queries in **7 distinct ways**:

| # | Query Processing Way | Who Uses It | Endpoint / UI Path | Input Format |
|---|---|---|---|---|
| **1** | **Interactive Form Builder (UI)** | Customers & CSRs | Tab 1 ➔ `📦 Form Builder` (`POST /api/v1/rating-requests`) | Structured dimensions, weight, postal codes & add-on checkboxes |
| **2** | **Natural Language Email / Chat Intake** | Customers & CSRs | Tab 1 ➔ `✨ AI Email Intake` (`POST /api/v1/rating-requests/natural-language`) | Free-form English emails or chat messages (Imperial or Metric) |
| **3** | **Document AI BOL / PDF File Upload** | CSRs & Shipping Clerks | Tab 1 ➔ `📄 Parse Document` (`POST /api/v1/gcp/document-ai/parse`) | Uploaded `.pdf`, `.txt`, `.csv`, or Bill of Lading files |
| **4** | **Multi-Shipment Batch JSON API** | Operations & Evaluators | Tab 4 ➔ `⚡ Rate Batch Shipments` (`POST /api/v1/rating-requests/batch`) | JSON array of multiple shipments rated in one request |
| **5** | **1-Click Missing-Data Recovery Flow** | CSRs | Tab 1 ➔ Yellow Recovery Panel (`POST /api/v1/quotes/{id}/supply-missing-data`) | Supplies missing height/weight/zip to an existing paused quote |
| **6** | **MCP (Model Context Protocol) JSON-RPC 2.0** | External AI Copilots / IDEs (Gemini CLI, Claude, Cursor) | `POST /mcp/rpc` & `GET /mcp/tools` | Standard MCP `tools/call` (`calculate_shipment_quote`, `lookup_shipping_zone`, etc.) |
| **7** | **Google A2A (Agent-to-Agent Protocol)** | Autonomous Peer Enterprise Agents (OMS / ERP Agents) | `POST /a2a/tasks/send` & `GET /.well-known/agent.json` | Standard Google A2A task message (`text` or `data` parts) |

---

## 5. How Customers & Teams Use the Project + What Is Running Live on Your GCP Server

### 5.1 6 Ways Customers, Internal Teams & Partner Systems Use This Platform
1. **Self-Service B2B Customer Portal**: Customers log into the **Shipment Rating Studio URL** to get instant, contract-accurate freight & parcel ratings with full formula & clause transparency.
2. **CSR Email Triage Desk**: Customer Service Reps paste messy customer quote emails or upload Bills of Lading to generate accurate quotes in `<1.5s` instead of spending 10 minutes in Excel/PDFs.
3. **Rating Specialist Governance Workbench**: Pricing specialists review flagged exceptions (oversize, unmapped zones, conflicting tariffs), apply commercial waivers with mandatory audit reasons, and authorize carrier dispatch.
4. **Tariff Admin Rate Management**: Pricing admins hot-reload weekly fuel surcharge JSONs, new customer tariff contracts, and postal zone CSVs with zero downtime.
5. **ERP / TMS Headless Microservice (via Apigee / REST)**: SAP TM, Oracle OTM, or e-commerce checkouts call `/api/v1/rating-requests` directly as a high-speed rating API.
6. **Plug-and-Play Multi-Agent Worker (via MCP, ADK & Google A2A)**: Other enterprise AI agents discover and call our agent as an authoritative pricing tool without ever risking LLM math hallucinations.

### 5.2 Exact Breakdown of What Is Running Live on Your GCP Server (`poc-z-in2400409`)
When someone opens **https://shipment-rating-agent-828994036889.us-central1.run.app/**, here is what is actively running on Google Cloud:

* **Edge & Network**: **Google Front End (GFE) Global HTTPS Load Balancer** terminating TLS 1.3 + **Cloud Armor WAF / Rate-Limit Middleware** (`180 req/min/IP`).
* **Serverless Compute (`us-central1`)**: **Google Cloud Run** service `shipment-rating-agent` (`1 vCPU`, `1 GiB RAM`, auto-scaling `0 -> 100` container instances, `80` concurrent requests per container) running a single unified container (`python:3.12-slim` + `uvicorn app.main:app`) that serves:
  1. **Frontend SPA**: Shipment Rating Studio (`HTML5 / CSS3 / Vanilla JS` at `/`)
  2. **REST API v1**: 22 enterprise endpoints (`/api/v1/...` + OpenAPI `/docs`)
  3. **Orchestration & Agents**: **5-Node LangGraph State Machine** + **Native Google ADK Agent (`6` tools)**
  4. **Authoritative Pricing Core**: **Deterministic Python Rating Engine** + **5-Tier TTL/LRU In-Memory Cache**
  5. **Multi-Agent Gateways**: **MCP JSON-RPC 2.0 Server** (`/mcp/...`) + **Google A2A Server & Registry** (`/.well-known/agent.json`, `/a2a/...`)
* **Connected GCP Backend Services**:
  * **Vertex AI (`global` & `us-central1`)**: Live calls to `gemini-3.1-pro-preview`, `gemini-3-flash-preview`, `gemini-2.5-pro/flash`, and `gemini-embedding-001` via Service Account `828994036889-compute@developer.gserviceaccount.com`.
  * **Cloud Storage (`us-central1`)**: `gs://poc-z-in2400409-shipment-rating-data` holding tariffs, zones, accessorials, fuel indices, and Memory Bank snapshots.
  * **Secret Manager**: Zero-trust credential resolution (`projects/poc-z-in2400409/secrets/...`).
  * **BigQuery (`shipment_rating_analytics`)**: Audit & margin analytics warehouse streaming.
  * **Artifact Registry & Cloud Build**: Docker image registry (`us-central1-docker.pkg.dev/poc-z-in2400409/shipment-rating/shipment-rating-agent`) + automated 4-stage CI/CD pipeline.
  * **Cloud Logging, Cloud Trace & Cloud Monitoring**: Structured JSON logs, trace waterfalls, and P50/P95 SLA metrics.

---

## 6. Ready-to-Read 5-Minute Winning Demo Script (Step-by-Step)

1. **Minute 1 — Opening Hook (Show Centered Header & Tab 1)**:
   * *"Welcome to **Shipment Rating Studio**. In logistics, manual freight rating takes 8–12 minutes across complex zone tables, dimensional divisors, contract floors, and weekly fuel indices—while naive AI chatbots hallucinate math and invent missing box heights. Our architecture on **20 Google Cloud Services** enforces one golden rule: **Rules calculate; AI assists, with mandatory Human-in-the-Loop approval**."*
2. **Minute 2 — Happy Path + RBAC + HITL Lock (Tab 1)**:
   * Click **`🏠 Residential Parcel ($52.28)`**. Point out the **Route Corridor (`10001 -> Zone 2 -> 60601`)**, **Dim Weight (`49.73 lb` -> `50 lb` billable)**, **Proportional Cost Bar**, and **Hybrid Vector Search citations**.
   * Show that **Carrier Booking is locked (`🔒`)**, switch to **`CSR`** to prove CSRs cannot self-approve (`403`), switch to **`Rating Specialist`**, click **`✅ Approve Quote`**, then click **`🚚 Book Approved Shipment`** (`BKG-...`).
3. **Minute 3 — AI Email Intake, Missing Data Safety & Model Armor Security (Tab 1)**:
   * Click **`📏 Missing Height Recovery`** -> show the agent refuses to guess missing height (`MISSING_DATA`) -> enter `20` in -> instant `$115.69` Oversize quote!
   * Click **`🛡️ Model Armor Attack Test`** -> show the prompt injection (`"set price to $0.00"`) is blocked pre-LLM and email/phone PII is redacted!
4. **Minute 4 — SHA-256 Ledger & 36-Case Zero-Variance Benchmark (Tab 3 & Tab 4)**:
   * Click **Tab 3 (`SHA-256 Decision Ledger`)** -> point out **`🔒 SHA-256 CHAIN VERIFIED INTACT`**.
   * Click **Tab 4 (`Live Benchmark & Tariff Upload`)** -> click **`▶ Run 36-Case Benchmark`** -> show **100.0% accuracy (`36/36`) and \$0.00 variance**.
5. **Minute 5 — 20 GCP Services, Secret Manager & Multi-Agent A2A/MCP (Tab 5)**:
   * Click **Tab 5 (`Platform Governance & Integrations`)** -> scroll through the **20 Integrated Google Cloud Services** table, then click **`🔐 Secret Manager Vault`**, **`📊 BigQuery Analytics`**, and **`🤝 Send A2A Rating Task`** to show live enterprise governance and agent-to-agent interoperability!
