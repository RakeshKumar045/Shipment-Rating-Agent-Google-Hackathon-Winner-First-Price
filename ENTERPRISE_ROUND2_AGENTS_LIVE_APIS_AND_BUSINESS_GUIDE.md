# Shipment Rating Studio — Enterprise Round-2 Upgrade Guide

> **Hackathon Project**: Enterprise Shipment Rating Agent (Team TTLH — Consumer InnovateAI)  
> **GCP Project**: `poc-z-in2400409` (`us-central1`) · **Live Cloud Run URL**: `https://shipment-rating-agent-828994036889.us-central1.run.app/`  
> **Core Architectural Guarantee**: **"Rules calculate; AI assists."** LLMs (`gemini-3.1-pro-preview`, `gemini-3-flash-preview`) and Embeddings (`gemini-embedding-001`) NEVER calculate prices, weights, discounts, competitor spreads, or annual 5-Lakh contract totals. 100% of pricing arithmetic executes in deterministic, unit-tested Python (`$0.00` variance).

---

## 1. Executive Summary of Round-2 Enterprise Capabilities

Following Round-1 evaluation clearance, the platform has been upgraded from a 5-tab static tariff workbench into a **7-tab Dynamic Multi-Modal Enterprise Supply Chain & Competitor Intelligence Platform**:

1. **5 Live Real-Time Zero-Key Public Logistics & Macro APIs** (`Zippopotam.us`, `OSRM OpenStreetMap Highway Router`, `U.S. EIA / St. Louis Fed Weekly Diesel`, `Open-Meteo Hub Weather`, `ExchangeRate-API Global FX`) with `TTLLRUCache` resilience and deterministic offline fallback.
2. **Multi-Modal Supply Chain Rating Engine** supporting **Vehicle Transport (Road Truck / Parcel Ground)** (`/139` divisor), **Trains (Rail Intermodal)** (`/194` divisor), and **Airlines (Priority Air Cargo)** (`/166` IATA divisor), including transit days, `$/mile`, and `kg CO2e` emissions.
3. **Dynamic Market Demand & Weather Pricing Engine** (`OFF_PEAK 0.94x`, `NORMAL 1.00x`, `HIGH_DEMAND 1.07x`, `PEAK_SURGE 1.14x` + live weather disruption factor) protected by **B2B Contractual Surge Caps** (e.g., `1.04x` cap for Strategic Tier accounts).
4. **Live Competitor Rate Comparison & Market Evaluation Metrics** benchmarking every quote side-by-side against **UPS Commercial**, **FedEx Enterprise**, **DHL Express**, and **BNSF / J.B. Hunt Intermodal**—exposing competitor fuel-on-accessorial compounding vs. our clean base-only fuel policy, Win-Rate %, and customer savings in `USD ($)`, `INR (₹)`, `EUR (€)`, `GBP (£)`, and `CAD (C$)`.
5. **Same-Corridor Space vs. Weight Physics Proof (`Location A → Location M`)**: Side-by-side deterministic proof showing why a **`10 kg` bulky shipment (`80 × 60 × 60 cm`)** is governed by **Dimensional Space (`Cube-Out`)** while a **`50 kg` compact shipment (`35 × 30 × 25 cm`)** on the exact same route `A → M` is governed by **Actual Scale Weight (`Weigh-Out`)**.
6. **Automated Customer Intelligence & Memory Recall**: Resolves enterprise accounts (`CUST-001`, `CUST-002`, `CUST-003`) from email domains (`orders@acmeretail.com`), company names, or account IDs and recalls historical approvals from Vertex AI Agent Memory Bank.
7. **1-Year Nationwide High-Volume Contract Quotation Engine (`5,00,000` / 5 Lakhs Boxes)**: Generates an executive 12-month multi-corridor (`Zone 2` to `Zone 8`) contract proposal with a **22% Mega-Enterprise (`5-Lakh+`) Volume Discount**, **50% Residential Waiver**, **16.5% Fuel Cap**, **100% Q4 Holiday Surge Waiver**, and **Q1–Q4 Financial Rollout** in both **USD (`$ Millions`)** and **INR (`₹ Crores`)**.

---

## 2. All 8 Specialized Industrial Agents (Roles, Behaviors & Deterministic Boundaries)

Accessible live via `GET /api/v1/enterprise/agents` and displayed in **Tab 7** of the UI:

| # | Agent ID | Specialized Agent Name | Core Purpose & Industrial Behavior | Calculates Prices? | Security & HITL Enforcement |
|---|---|---|---|---|---|
| 1 | `AGENT-01-MODEL-ARMOR-SECURITY` | **Security, WAF & Model Armor Guard Agent** | Pre-execution security gate screening emails, PDFs, JSONs, and API calls. Blocks prompt injection, SQLi/XSS, and price-tampering instructions pre-LLM; redacts EMAIL/PHONE/SSN/CC PII. | **No (`False`)** — Security Gate | Blocks malicious requests immediately as `INVALID_INPUT` and logs `SECURITY_THREAT_BLOCKED`. |
| 2 | `AGENT-02-CUSTOMER-INTELLIGENCE-INTAKE` | **Customer Identification & Omnichannel Intake Agent** | Auto-identifies B2B customer accounts/tiers (`CUST-001`, `CUST-002`, `CUST-003`) from email domains, company names, or account IDs; recalls Vertex AI Memory Bank history; extracts specs from Email, PDF/BOL, JSON, or API without guessing missing dimensions. | **No (`False`)** — Identity & Intake | Halts incomplete or approximate (`"roughly 20 kg"`) inputs at `MISSING_DATA` for CSR confirmation. |
| 3 | `AGENT-03-LIVE-LOGISTICS-TELEMETRY` | **Live Logistics, Fuel, Routing, Weather & FX API Agent** | Queries 5 live external feeds (`Zippopotam.us` GPS, `OSRM` highway miles/hours, `U.S. EIA/FRED` weekly diesel `$/gal`, `Open-Meteo` corridor weather risk, and `Open.er-api` live `USD/INR/EUR` FX) with `TTLLRUCache` resilience. | **No (`False`)** — Telemetry Ingestion | Supplies auditable market inputs with source provenance tags (`LIVE_API` vs `FALLBACK`). |
| 4 | `AGENT-04-MULTIMODAL-PHYSICS-RATING` | **Deterministic Multi-Modal & Space-vs-Weight Rating Agent** | Pure Python calculator across **Vehicle Road** (`/139`), **Rail Trains** (`/194`), and **Airlines Air Cargo** (`/166`). Enforces metric `cm/kg` conversion, solves `Cube-Out` (`10 kg` bulky) vs `Weigh-Out` (`50 kg` compact), contract discounts & `$18.00` floor. | **Yes (`True`)** — **100% Deterministic Python** | `$0.00` LLM variance; escalates oversize/hazmat/high-value quotes to specialist HITL. |
| 5 | `AGENT-05-DYNAMIC-DEMAND-PRICING` | **Dynamic Market Demand & Contract Surge-Cap Agent** | Adjusts dynamic quotes using live weather disruption, diesel delta, and corridor demand (`OFF_PEAK 0.96x` → `PEAK_SURGE 1.09x`) while enforcing B2B contractual surge caps (`1.04x` max for `CUST-001`). | **Yes (`True`)** — **100% Deterministic Python** | Surge multipliers cannot exceed contractual ceiling; flags high-surge (`>1.06x`) quotes for specialist review. |
| 6 | `AGENT-06-COMPETITOR-BENCHMARK-EVAL` | **Market Competitor Rate & Evaluation Metrics Agent** | Benchmarks our quote against **UPS Commercial**, **FedEx Enterprise**, **DHL Express**, and **BNSF / J.B. Hunt Intermodal**, scoring Win-Rate %, savings `$`, `$/mile`, `$/lb`, fuel compounding differences, and `kg CO2e`. | **Yes (`True`)** — **100% Deterministic Python** | Read-only comparative analytics; never modifies locked customer tariffs without human override. |
| 7 | `AGENT-07-ANNUAL-ENTERPRISE-CONTRACT` | **Enterprise 1-Year High-Volume (5-Lakh Boxes) RFx Contract Agent** | Generates deterministic 12-month nationwide volume quotations (`500,000` / 5 Lakh boxes/year) modeling `Q1–Q4` seasonality, national zone distribution, multi-modal split, `22%` 5-Lakh tier discount, and live `USD` + `INR (₹ Crores)` schedules. | **Yes (`True`)** — **100% Deterministic Python** | Every annual enterprise contract locks in `HUMAN_REVIEW_REQUIRED` prior to customer issuance. |
| 8 | `AGENT-08-GOVERNANCE-HITL-LEDGER` | **Explainability, Mandatory HITL & SHA-256 Audit Ledger Agent** | Generates grounded policy explanations (`gemini-embedding-001`), verifies narrative figures match deterministic math, enforces RBAC approval locks, and seals SHA-256 + BigQuery audit logs. | **No (`False`)** — Governance & Cryptographic Ledger | Hard HTTP `409` gate prevents unapproved carrier booking; continuous SHA-256 hash-chain verification. |

```mermaid
flowchart TD
    IN["Omnichannel Inputs: Email / Chat / Structured Form / PDF BOL / MCP / A2A / Live Market UI"] --> AGT01["AGT-01: Omnichannel Intake & Document AI Agent (Model Armor Guarded)"]
    IN --> AGT02["AGT-02: Customer Identity & Memory Bank Agent"]
    AGT02 --> AGT03["AGT-03: Live Public APIs Agent (Zippopotam + OSRM + EIA Diesel + Open-Meteo + FX)"]
    AGT01 --> AGT04["AGT-04: Deterministic Python Multi-Modal Engine (Vehicle /139 · Trains /194 · Airlines /166)"]
    AGT03 --> AGT04
    AGT04 --> AGT05["AGT-05: Dynamic Market Demand & Contractual Surge Cap Engine"]
    AGT05 --> AGT06["AGT-06: Competitor Benchmarking & Market Evaluation Engine (UPS · FedEx · DHL · BNSF)"]
    AGT05 --> AGT07["AGT-07: 1-Year Nationwide Contract Engine (5,00,000 / 5 Lakhs Boxes)"]
    AGT06 --> AGT08["AGT-08: Mandatory HITL Gate + Grounded RAG Explanation + SHA-256 Decision Ledger"]
    AGT07 --> AGT08
```

---

## 3. Live Real-Time Public Logistics & Market APIs Integrated

Implemented in [live_logistics_api_service.py](file:///c:/Users/rakeshkumar/Documents/Shipment-Rating-Agent-Hackthon-Use-Case/app/services/live_logistics_api_service.py) and exposed via `GET /api/v1/enterprise/live-corridor`:

| # | Live Data Domain | Public Real-Time API Endpoint | How Shipment Rating Studio Uses It | Fallback Strategy |
|---|---|---|---|---|
| 1 | **Postal Hub Geolocation** | `https://api.zippopotam.us/us/{zip}` | Resolves live origin & destination city, state, and exact latitude/longitude coordinates for any US postal code. | Curated 3-digit ZIP hub coordinate matrix + deterministic haversine math. |
| 2 | **Actual Highway Routing & Drive Hours** | `https://router.project-osrm.org/route/v1/driving/{lon1},{lat1};{lon2},{lat2}` | Computes real-world OpenStreetMap interstate driving distance (miles) and truck transit hours between origin and destination hubs. | Geodesic haversine distance × `1.19` highway circuity factor. |
| 3 | **Official U.S. Weekly On-Highway Diesel** | `https://fred.stlouisfed.org/graph/fredgraph.csv?id=GASDESW` | Fetches official U.S. Energy Information Administration (EIA) retail diesel (`$/gallon`) and computes the live market fuel surcharge index (`14%–32%`). | Latest verified EIA benchmark (`$3.568/gal` → `18.5%` index). |
| 4 | **Corridor Weather & Disruption Risk** | `https://api.open-meteo.com/v1/forecast?...` | Fetches real-time temperature, wind speed (`km/h`), precipitation (`mm`), and WMO weather code at destination hub to detect storm/snow surcharge risk (`NORMAL`, `ELEVATED_WEATHER`, `SEVERE_DISRUPTION`). | Deterministic `NORMAL` (`1.00x` weather factor) corridor baseline. |
| 5 | **Global Multi-Currency FX Rates** | `https://open.er-api.com/v6/latest/USD` | Converts every spot quote, competitor benchmark, and 5-Lakh annual contract live into **`INR (₹)`**, **`EUR (€)`**, **`GBP (£)`**, **`CAD (C$)`**, or **`USD ($)`**. | Verified reference FX table (`1 USD = ₹86.45`). |

---

## 4. Enterprise Business Scenarios & Deterministic Physics Proofs

### 4.1 Multi-Modal Supply Chain Rating (`Airlines` vs. `Trains` vs. `Vehicle Transport`)
Implemented in [enterprise_market_engine.py](file:///c:/Users/rakeshkumar/Documents/Shipment-Rating-Agent-Hackthon-Use-Case/app/services/enterprise_market_engine.py):
- **Vehicle Transport (`VEHICLE_TRANSPORT`)**: Dimensional divisor **`139 in³/lb`**, balanced door-to-door ground transit (`1–5 days`), moderate carbon footprint (`0.162 kg CO2e / ton-mile`).
- **Trains (`TRAINS` — Rail Intermodal)**: Generous volumetric divisor **`194 in³/lb`**, `~28%` lower linehaul cost on long-haul corridors (`Zone 4–8`), and **`72%` lower carbon emissions** (`0.045 kg CO2e / ton-mile`) — ideal for bulky cargo!
- **Airlines (`AIRLINES` — Priority Air Cargo)**: Strict IATA volumetric divisor **`166 in³/lb`**, next-day/2-day express speed across coast-to-coast corridors, premium linehaul + jet-fuel index.

### 4.2 Same-Corridor (`Location A → Location M`) Space vs. Weight Proof (`10 kg` High-Space vs. `50 kg` Small-Space)
Tested via `POST /api/v1/enterprise/space-vs-weight-compare` and rendered interactively at the bottom of **Tab 6**:
- **Fixed Route**: `Location A` (`10001 New York, NY`) $\rightarrow$ `Location M` (`90001 Los Angeles, CA`) — **exact same origin, destination, zone (`Zone 8`), and highway distance (`~2,790 miles`)**.
- **Case 14a — Light Cargo (`10 kg` / `22.05 lb`) Taking Huge Space (`80 × 60 × 60 cm` = `17,575 in³`)**:
  - Road Dimensional Weight (`/139`) = **`126.44 lb`** (`> 22.05 lb` scale weight) + longest side/girth triggers **`+$75.00` Oversize Surcharge**.
  - **Result**: Governed by **`SPACE_DIMENSIONAL_WEIGHT (Cube-Out)`** — billed at **`126.44 lb`** (`5.7x` its actual scale weight!) because it consumes scarce trailer/aircraft volume. Switching to **Trains (`/194` divisor)** drops billable weight to **`90.59 lb`** and cuts total cost dramatically.
- **Case 14b — Heavy Dense Cargo (`50 kg` / `110.23 lb`) Taking Small Space (`35 × 30 × 25 cm` = `1,602 in³`)**:
  - Road Dimensional Weight (`/139`) = **`11.52 lb`** (`< 110.23 lb` scale weight), compact box triggers **`$0.00` Oversize Surcharge**.
  - **Result**: Governed by **`ACTUAL_SCALE_WEIGHT (Weigh-Out)`** — billed at **`110.23 lb`**. Even though Case 14b is **5× heavier on the scale (`50 kg` vs `10 kg`)**, Case 14a (`10 kg` bulky) actually costs **more** on Road/Air due to volumetric space physics and oversize handling!

### 4.3 Live Competitor Comparison & Market Evaluation Metrics
Every quote in **Tab 6** (`POST /api/v1/enterprise/multimodal-quote`) computes transparent market evaluation KPIs against 4 industrial benchmarks:
1. **UPS Commercial** (compounds fuel surcharge on Base + Accessorials; `/139` divisor)
2. **FedEx Enterprise** (compounds fuel surcharge on Base + Residential/Oversize fees; `/139` divisor)
3. **DHL Express Domestic Air** (express air tariff; `/166` divisor)
4. **BNSF / J.B. Hunt Intermodal** (rail drayage + fuel schedule; `/194` divisor)

**Market Evaluation Metrics Returned**:
- `competitor_price_win_rate_pct` (% of major carriers beaten on price)
- `customer_savings_vs_market_avg_usd` & `customer_savings_vs_market_avg_pct`
- `surge_cap_protection_triggered` (proves contractual cap saved the shipper money during `PEAK_SURGE`)
- `recommended_cheapest_mode`, `recommended_fastest_mode`, and `recommended_greenest_mode`

### 4.4 1-Year Nationwide High-Volume Contract Quotation (`5,00,000` / 5 Lakhs Boxes)
Tested via `POST /api/v1/enterprise/annual-contract-quote` and rendered interactively in **Tab 7**:
- Models **`500,000` boxes/year (`5.0 Lakhs`)** distributed across all nationwide shipping zones (`Zone 2` Metro `18%`, `Zone 3` `22%`, `Zone 4` `20%`, `Zone 5` `16%`, `Zone 6` `11%`, `Zone 7` `7%`, `Zone 8` Coast-to-Coast `6%`) and customizable Multi-Modal Split (`65% Vehicle`, `25% Train`, `10% Airline`).
- Automatically unlocks **`TIER_5_LAKH_MEGA_ENTERPRISE` privileges**:
  - **`22.0%` Volume Tier Base Discount**
  - **`50.0%` Residential Surcharge Waiver**
  - **`16.5%` Hard Annual Fuel Surcharge Cap** (protects shipper even if live EIA diesel spikes to `25%+`)
  - **`100%` Q4 Peak Holiday Surge Waiver** (`155,000` Q4 boxes ship at locked contract rates with `$0` surge fee)
- Outputs per-box and 12-month totals in both **USD (`$ Millions`)** and live **INR (`₹ Crores`)**, `Q1–Q4` quarterly budget table, and writes an `ANNUAL_ENTERPRISE_CONTRACT_QUOTED` audit record to the SHA-256 Decision Ledger under `PENDING_EXECUTIVE_PRICING_BOARD_APPROVAL`.

---

## 5. Interactive Demo Walkthrough for Tabs 6 & 7

### Tab 6: `Live APIs, Multi-Modal & Competitors`
1. Click **Tab 6** in the top navigation bar. Watch the green **`5/5 LIVE PUBLIC APIS`** badge populate live city names (`Zippopotam`), real interstate miles (`OSRM`), official U.S. EIA weekly diesel `$/gal`, `Open-Meteo` hub temperature/risk, and live `USD/INR/EUR` FX rates.
2. Click the 4 quick-demo preset buttons:
   - **Road Parcel**: Shows `CUST-001` (`orders@acmeretail.com`) beating UPS & FedEx because we apply fuel strictly on discounted base rate (no fee compounding).
   - **Priority Airline**: Switches to `AIRLINES` (`/166` IATA divisor) from Los Angeles (`90001`) to New York (`10001`) and benchmarks against DHL Express & FedEx Air.
   - **Rail Intermodal (Metric)**: Normalizes `75 × 55 × 50 cm`, `28 kg` (`× 3` cartons) on `TRAINS` (`/194` divisor) with `72%` lower `CO2e` emissions.
   - **Peak Demand Surge (Capped!)**: Simulates `PEAK_SURGE` (`1.14x` spot market) while proving `CUST-001`'s contractual **`1.04x` Surge Cap** automatically shields the customer!
3. Switch **Display Currency** from `USD ($)` to **`INR (₹)`** to see live FX conversion across all modes and competitor columns instantly.
4. Scroll down to **Same-Corridor Space vs. Weight Physics Proof (`Location A → Location M`)** to show judges `Case 14a (10 kg, 80×60×60 cm -> Cube-Out)` vs. `Case 14b (50 kg, 35×30×25 cm -> Weigh-Out)` side-by-side.

### Tab 7: `Enterprise BI & 1-Yr (5-Lakh) Contract`
1. Click **Tab 7** to view the **Dynamic Enterprise Supply Chain & Live Macro Dashboard** (real-time processed ratings from SQLite/Cloud SQL, live GMV, estimated savings vs. competitors, live EIA diesel, live `USD/INR`, and 8 active agents).
2. In **Automated Customer Intelligence**, type `orders@acmeretail.com` or `Northwind` and click **Identify & Load Contract** — watch `AGT-02` auto-populate the customer's tier, discount %, surge cap, and recalled Memory Bank quotes.
3. In **1-Year Nationwide High-Volume Contract Quotation (`5,00,000` / 5 Lakhs Boxes)**, click **Calculate 1-Yr (5-Lakh) Contract** — review the `22%` Mega-Enterprise discount, per-box rate vs. market average, multi-million USD / multi-Crore INR annual savings, and the `Q1–Q4` quarterly rollout table (`500,000` total boxes with Q4 Peak Surge Waived).
4. Scroll down to the **8 Specialized Industrial Agents** table to walk evaluators through how every agent collaborates while keeping pricing 100% deterministic (`llm_calculates_prices = False`) and human-governed.
