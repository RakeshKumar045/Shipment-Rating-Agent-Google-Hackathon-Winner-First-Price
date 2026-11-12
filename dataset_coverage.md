# Dataset Coverage & Benchmark Verification Matrix

The synthetic and extended benchmark datasets in `data/` validate all deterministic rating rules, unit conversions, natural-language extractions, security guardrails, exception escalations, and Human-in-the-Loop (HITL) approval paths for the **Shipment Rating Agent**.

## 1. Scenario Coverage Matrix (Standard, Extended, Validation & NL Suites)

| Test Area | Shipment / Request IDs | Expected Deterministic & Workflow Behavior |
|---|---|---|
| **Zone 1 Derivation** | `SHP-1004`, `SHP-2001`, `SHP-2005` | Derive Zone 1 from 3-digit postal prefixes (`100->100`) and cite `ZONE-100-100` |
| **Zone 2 Derivation** | `SHP-1001`, `SHP-1005`, `SHP-1007`, `SHP-1008`, `SHP-1009`, `SHP-2002`, `SHP-2004`, `SHP-2006`, `SHP-2008`, `SHP-2009` | Derive Zone 2 (`100->606` or `606->100`) and cite zone rule |
| **Zone 3 Derivation** | `SHP-1003`, `SHP-1006`, `SHP-2003`, `SHP-2007`, `SHP-2010` | Derive Zone 3 (`100->941`, `303->606`) and cite zone rule |
| **0.00–5.00 lb Weight Band** | `SHP-1005`, `SHP-2001`, `SHP-2007` | Select `RATE-W0-5` rate and apply \$18.00 minimum charge floor |
| **5.01–10.00 lb Weight Band** | `SHP-1004`, `SHP-1006`, `SHP-1008`, `SHP-2002` | Select `RATE-W5-10` rate (boundary `10 lb` tested by `SHP-1008`) |
| **10.01–20.00 lb Weight Band** | `SHP-1007`, `SHP-1009`, `SHP-2004` | Select `RATE-W10-20` rate |
| **20.01–50.00 lb Weight Band** | `SHP-1001`, `SHP-2003`, `SHP-2006`, `SHP-2008`, `SHP-2009`, `SHP-2010` | Select `RATE-W20-50` rate (boundary `50 lb` tested by `SHP-1001` & `SHP-2008`) |
| **50.01–150.00 lb Weight Band** | `SHP-1003`, `SHP-2005` | Select `RATE-W50-150` rate |
| **Minimum Charge Floor (\$18.00)** | `SHP-1004`, `SHP-1005`, `SHP-1008`, `SHP-2001`, `SHP-2002`, `SHP-2007` | Enforce `Adjusted Base = max(Discounted Base, $18.00)` -> \$18.00 + \$3.33 fuel = **\$21.33** |
| **Customer Discount (5%)** | All calculable `CUST-001` shipments | Apply 5.0% contract discount before minimum-charge comparison |
| **Fuel Surcharge (18.5%)** | All calculable shipments | Apply `FUEL-2025-W01` (18.5%) to Adjusted Base charge |
| **Residential Accessorial (+\$5)** | `SHP-1001`, `SHP-1003`, `SHP-1009`, `SHP-2004`, `SHP-2010` | Apply `ACC-RES-001` (\$5.00 flat) |
| **Oversize Handling (+\$15 + Review)** | `SHP-1003`, `SHP-2006`, `SHP-2010` | Trigger `ACC-OVR-001` (`length_in > 30` or flag), add \$15.00, set `requires_human_review = true` |
| **Multi-Package Aggregation** | `SHP-1009`, `SHP-2004`, `NLR-004` | Compute per-package `ceil(max(actual, dim))` and sum shipment billable weight |
| **Metric Unit Normalization** | `SHP-2009`, `NLR-005` | Convert `cm -> in` (`/ 2.54`) and `kg -> lb` (`* 2.20462`) prior to dim-weight math |
| **Missing Dimension Detection** | `SHP-1002`, `NLR-002` | Halt at `MISSING_DATA` (`packages[0].height_in`) — never guess missing inputs |
| **Approximate NL Measurements** | `NLR-007` | Flag `"approximately"` / `"about"` as `APPROXIMATE_VALUE_REQUIRES_CONFIRMATION` (`MISSING_DATA`) |
| **Unmapped Postal Prefix** | `SHP-1010` | Escalate to `HUMAN_REVIEW_REQUIRED` (`ZONE_NOT_FOUND` for `99999`) |
| **Unsupported Service Level** | `SHP-1011`, `NLR-006` | Escalate to `HUMAN_REVIEW_REQUIRED` (`UNSUPPORTED_SERVICE_LEVEL` for `EXPRESS`) |
| **Missing Customer Tariff** | `SHP-1012` | Escalate to `HUMAN_REVIEW_REQUIRED` (`TARIFF_NOT_FOUND` for `CUST-999`) |
| **Unsupported Commodity (DG)** | `SHP-2011`, `NLR-008` | Escalate to `HUMAN_REVIEW_REQUIRED` (`UNSUPPORTED_COMMODITY` for `DANGEROUS_GOODS`) |
| **Manual Tariff Override** | `SHP-2012` | Escalate to `HUMAN_REVIEW_REQUIRED` (`TARIFF_OVERRIDE` for legacy `V2`) |
| **Conflicting Active Tariffs** | `CUST-004` (`TARIFF-CONFLICT-A` vs `B`) | Escalate to `HUMAN_REVIEW_REQUIRED` (`CONFLICTING_TARIFF_RULES`) |
| **Schema & Data Quality Guards** | `INVALID-001`..`INVALID-004` | Reject negative dimensions, zero weight, empty packages, and blank origin postal code |

---

## 2. Verified `data/` Inventory (All 15 Files)

| File Name | Records | Purpose | Verification Status |
|---|---:|---|---|
| `customers.json` | 4 | Customer accounts (`CUST-001`, `CUST-002`, inactive `CUST-003`, conflicting-tariff demo `CUST-004`) | Verified & enriched |
| `tariffs.json` | 4 | Active versioned tariffs (`TARIFF-CUST001-V3` extended through `2027-12-31`, `TARIFF-CUST002-V1`, `TARIFF-CONFLICT-A/B`) | Verified & fixed expiration/referential gaps |
| `zone_table.csv` | 16 | Complete symmetric 3-digit prefix matrix across `100`, `303`, `606`, `941` (`999` intentionally unmapped) | Verified & completed symmetric pairs |
| `fuel_index.json` | 1 | Active weekly fuel surcharge (`FUEL-2025-W01` at `18.5%`) | Verified |
| `accessorial_rules.json` | 2 | `ACC-RES-001` (\$5.00 residential) & `ACC-OVR-001` (\$15.00 oversize `length_in > 30` + specialist review) | Verified |
| `shipments.json` | 12 | Primary benchmark scenarios (`SHP-1001`..`SHP-1012`) | Verified |
| `expected_results.json` | 12 | Authoritative expected outputs for `SHP-1001`..`SHP-1012` | Fixed \$18 min-charge bug on `SHP-1004` & `SHP-1008` + dim rounding |
| `benchmark_results.csv` | 12 | Summary CSV benchmark totals for `SHP-1001`..`SHP-1012` | Fixed `SHP-1004` (`21.33`) & `SHP-1008` (`21.33`) |
| `additional_shipments.json` | 12 | Extended scenarios (`SHP-2001`..`SHP-2012`: metric, multi-pkg, DG, manual tariff override) | Verified |
| `additional_expected_results.json` | 12 | Authoritative expected outputs for `SHP-2001`..`SHP-2012` | Fixed \$18 min-charge bug on `SHP-2002` (`21.33`) + `SHP-2008` dim rounding |
| `invalid_shipments.json` | 4 | Negative dimension, zero weight, empty package array, empty postal code (`INVALID-001`..`004`) | Verified |
| `natural_language_requests.json` | 8 | Unstructured CSR emails/prompts (`NLR-001`..`NLR-008`) | Verified (100% pass) |
| `exception_cases.json` | 5 | Expected escalation routing metadata (`EXC-001`..`EXC-005`) | Verified |
| `tariff_exception_cases.json` | 6 | Tariff & scope exception definitions (`TARIFF-EXC-001`..`006`) | Verified |
| `approval_actions.json` | 4 | Sample HITL specialist approval, override, and rejection audit actions (`APR-2001`..`2004`) | Verified |

---

## 3. End-to-End Automated Validation Path

```text
Shipment Input (Structured JSON / Batch / Natural Language Text)
     │
     ▼
Model Armor Security Guard (Prompt-Injection Block + PII Redaction)
     │
     ▼
Schema Validation & Metric/Imperial Unit Normalization
     │
     ▼
Missing & Invalid Data Detection ──► MISSING_DATA / INVALID_INPUT (Interactive CSR Fix)
     │
     ▼
3-Digit Postal Prefix Zone Lookup (Cached) ──► ZONE_NOT_FOUND -> Specialist Queue
     │
     ▼
Customer Tariff & Service Lookup (Cached) ──► TARIFF_NOT_FOUND / CONFLICTING -> Specialist Queue
     │
     ▼
Package-Level Dimensional & Ceiling Billable-Weight Calculation
     │
     ▼
Gap-Free Weight-Break Selection -> Base Rate -> Discount -> Minimum-Charge Floor
     │
     ▼
Fuel Surcharge (18.5%) + Eligible Accessorials (Residential / Oversize)
     │
     ▼
Semantic Policy Clause Citations (Google Embeddings) + Grounded Explanation (Gemini 2.5)
     │
     ▼
Mandatory Human-in-the-Loop Gate (Approve / Override with Reason / Reject)
     │
     ▼
Mock Carrier Booking + Tamper-Evident SHA-256 Decision Log
```
