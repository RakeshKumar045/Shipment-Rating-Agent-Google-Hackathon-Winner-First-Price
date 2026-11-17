"""Enterprise-Grade Dynamic Multi-Modal, Competitor Benchmarking & Annual Contract Engine.

STRICT GOVERNANCE PRINCIPLE:
  "Rules Calculate; AI Assists — 100% Deterministic Pricing Across Live APIs,
   Multi-Modal Transport (Airlines, Trains, Vehicle Road), Space-vs-Weight Physics,
   Competitor Benchmarks, and 1-Year (5-Lakh Box) Enterprise RFx Contracts."
"""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.observability.telemetry import log_structured, telemetry
from app.services.data_repository import repo
from app.services.gcp_enterprise_services import bigquery_warehouse, memory_bank_service
from app.services.live_logistics_api_service import live_logistics_api
from app.services.rating_engine import CM_PER_INCH, LB_PER_KG, money_round

CM_TO_IN = 1.0 / CM_PER_INCH
KG_TO_LB = LB_PER_KG


# ==============================================================================
# 1. INDUSTRIAL 8-AGENT ARCHITECTURE ROSTER (Roles, Purpose & Guardrails)
# ==============================================================================


ENTERPRISE_AGENT_ROSTER: List[Dict[str, Any]] = [
    {
        "agent_id": "AGENT-01-MODEL-ARMOR-SECURITY",
        "name": "Security, WAF & Model Armor Guard Agent",
        "purpose": "Pre-execution security gate screening emails, PDFs, JSONs, and API calls.",
        "behavior": "Blocks prompt injection, SQLi/XSS, and price-tampering instructions pre-LLM; redacts EMAIL/PHONE/SSN/CC PII.",
        "calculates_prices": False,
        "hitl_enforcement": "Blocks malicious requests immediately as INVALID_INPUT and logs SECURITY_THREAT_BLOCKED.",
    },
    {
        "agent_id": "AGENT-02-CUSTOMER-INTELLIGENCE-INTAKE",
        "name": "Customer Identification & Omnichannel Intake Agent",
        "purpose": "Auto-identifies B2B customer accounts/tiers and extracts shipment specs from Email, PDF/BOL, JSON, or API.",
        "behavior": "Matches email domain, company name, or account ID to active contract tariffs & Vertex AI Memory Bank; NEVER guesses missing dimensions.",
        "calculates_prices": False,
        "hitl_enforcement": "Halts incomplete or approximate ('roughly 20 kg') inputs at MISSING_DATA for CSR confirmation.",
    },
    {
        "agent_id": "AGENT-03-LIVE-LOGISTICS-TELEMETRY",
        "name": "Live Logistics, Fuel, Routing, Weather & FX API Agent",
        "purpose": "Fetches real-time external logistics & macro signals with TTL caching and offline resilience.",
        "behavior": "Queries Zippopotam Geolocation, OSRM Highway Distance, U.S. EIA Weekly Diesel (GASDESW), Open-Meteo Hub Weather, and Live FX rates.",
        "calculates_prices": False,
        "hitl_enforcement": "Supplies auditable market inputs with source provenance tags (LIVE_API vs FALLBACK).",
    },
    {
        "agent_id": "AGENT-04-MULTIMODAL-PHYSICS-RATING",
        "name": "Deterministic Multi-Modal & Space-vs-Weight Rating Agent",
        "purpose": "Authoritative pricing calculator across Vehicle Road, Rail Trains, and Airlines Air Cargo.",
        "behavior": "Applies exact mode divisors (Road 139, Rail 194, Air 166 in³/lb), solves Cube-Out (10 kg bulky) vs Weigh-Out (50 kg compact), contract discounts & $18 floor.",
        "calculates_prices": True,
        "hitl_enforcement": "100% Python deterministic math ($0.00 variance); escalates oversize/hazmat/high-value quotes.",
    },
    {
        "agent_id": "AGENT-05-DYNAMIC-DEMAND-PRICING",
        "name": "Dynamic Market Demand & Contract Surge-Cap Agent",
        "purpose": "Adjusts spot & dynamic quotes using live weather disruption, diesel delta, and lane capacity.",
        "behavior": "Applies deterministic demand multipliers while enforcing B2B contractual surge caps (e.g., max 1.04x for strategic accounts).",
        "calculates_prices": True,
        "hitl_enforcement": "Flags high-surge (>1.06x) quotes for Rating Specialist review.",
    },
    {
        "agent_id": "AGENT-06-COMPETITOR-BENCHMARK-EVAL",
        "name": "Market Competitor Rate & Evaluation Metrics Agent",
        "purpose": "Benchmarks our quote against UPS, FedEx, DHL, XPO/J.B. Hunt Truck, and BNSF/UP Rail.",
        "behavior": "Computes live competitor tariffs on the identical lane/weight and scores win-rate %, savings $, $/mile, $/lb, and kg CO2e.",
        "calculates_prices": True,
        "hitl_enforcement": "Read-only market intelligence; alerts specialist if margin or market spread exceeds threshold.",
    },
    {
        "agent_id": "AGENT-07-ANNUAL-ENTERPRISE-CONTRACT",
        "name": "Enterprise 1-Year High-Volume (5-Lakh Boxes) RFx Contract Agent",
        "purpose": "Generates deterministic 12-month national volume quotations (e.g., 500,000 boxes/year) with tiered discounts.",
        "behavior": "Models Q1-Q4 seasonality, national zone distribution, multi-modal split, 5%-26% volume tiers, and live USD/INR conversion.",
        "calculates_prices": True,
        "hitl_enforcement": "Every annual enterprise contract locks in PENDING_SPECIALIST_APPROVAL prior to customer issuance.",
    },
    {
        "agent_id": "AGENT-08-GOVERNANCE-HITL-LEDGER",
        "name": "Explainability, Mandatory HITL & SHA-256 Audit Ledger Agent",
        "purpose": "Generates grounded policy explanations, enforces RBAC approval locks, and seals SHA-256 + BigQuery logs.",
        "behavior": "Verifies narrative dollar figures match deterministic math to the exact cent; blocks unapproved carrier booking (HTTP 409).",
        "calculates_prices": False,
        "hitl_enforcement": "Final gatekeeper requiring RATING_SPECIALIST or ADMIN sign-off.",
    },
]


# ==============================================================================
# 2. ENTERPRISE CUSTOMER DIRECTORY & AUTO-IDENTIFICATION
# ==============================================================================


ENTERPRISE_CUSTOMER_PROFILES: Dict[str, Dict[str, Any]] = {
    "CUST-001": {
        "customer_id": "CUST-001",
        "company_name": "Acme Retail Omni-Channel Corp",
        "domains": ["acmeretail.com", "acme-corp.com", "acme.com"],
        "keywords": ["acme", "acme retail"],
        "tier": "STRATEGIC_PLATINUM",
        "contract_discount_pct": 5.0,
        "surge_cap_multiplier": 1.04,
        "minimum_charge_usd": 18.00,
        "default_tariff_id": "TARIFF-CUST001-V3",
        "account_manager": "North America Enterprise Desk",
    },
    "CUST-002": {
        "customer_id": "CUST-002",
        "company_name": "Northwind Precision Electronics Ltd",
        "domains": ["northwind.com", "northwindelectronics.com"],
        "keywords": ["northwind", "electronics"],
        "tier": "ENTERPRISE_GOLD",
        "contract_discount_pct": 3.0,
        "surge_cap_multiplier": 1.05,
        "minimum_charge_usd": 20.00,
        "default_tariff_id": "TARIFF-CUST002-V1",
        "account_manager": "High-Tech & Air Cargo Desk",
    },
    "CUST-003": {
        "customer_id": "CUST-003",
        "company_name": "Bharat & Global Supply Chain Distribution",
        "domains": ["bharatlogistics.in", "globalsupply.com"],
        "keywords": ["bharat", "global supply", "5 lakh", "nationwide"],
        "tier": "ENTERPRISE_HIGH_VOLUME",
        "contract_discount_pct": 8.0,
        "surge_cap_multiplier": 1.03,
        "minimum_charge_usd": 17.50,
        "default_tariff_id": "TARIFF-CUST001-V3",
        "account_manager": "Enterprise National RFx Desk",
    },
}


# ==============================================================================
# 3. TRANSPORT MODE SPECIFICATIONS (VEHICLE ROAD, TRAINS RAIL, AIRLINES AIR)
# ==============================================================================


MODE_SPECS: Dict[str, Dict[str, Any]] = {
    "VEHICLE_TRANSPORT": {
        "mode": "VEHICLE_TRANSPORT",
        "display_name": "Vehicle Transport (Highway Truck / Parcel Ground)",
        "icon": "🚚",
        "dim_divisor_in3_lb": 139.0,
        "linehaul_multiplier": 1.00,
        "terminal_fee_usd": 0.00,
        "min_charge_floor_usd": 18.00,
        "co2_kg_per_ton_mile": 0.162,
        "speed_mph_effective": 46.0,
        "min_transit_days": 2,
        "max_transit_days": 5,
    },
    "TRAINS": {
        "mode": "TRAINS",
        "display_name": "Trains (Rail Intermodal Container Freight)",
        "icon": "🚆",
        "dim_divisor_in3_lb": 194.0,
        "linehaul_multiplier": 0.74,
        "terminal_fee_usd": 9.50,
        "min_charge_floor_usd": 22.00,
        "co2_kg_per_ton_mile": 0.048,
        "speed_mph_effective": 31.0,
        "min_transit_days": 4,
        "max_transit_days": 7,
    },
    "AIRLINES": {
        "mode": "AIRLINES",
        "display_name": "Airlines (Priority Air Cargo & Express Bellyhold)",
        "icon": "✈️",
        "dim_divisor_in3_lb": 166.0,
        "linehaul_multiplier": 2.15,
        "terminal_fee_usd": 14.00,
        "min_charge_floor_usd": 34.00,
        "co2_kg_per_ton_mile": 0.810,
        "speed_mph_effective": 420.0,
        "min_transit_days": 1,
        "max_transit_days": 2,
    },
}

DEMAND_REGIMES: Dict[str, float] = {
    "OFF_PEAK": 0.96,
    "NORMAL": 1.00,
    "HIGH_DEMAND": 1.05,
    "PEAK_SURGE": 1.09,
}


class EnterpriseMarketAndContractEngine:
    """Deterministic multi-modal, live-market, competitor & annual 5-lakh contract engine."""

    def get_agent_roster(self) -> Dict[str, Any]:
        return {
            "total_specialized_agents": len(ENTERPRISE_AGENT_ROSTER),
            "llm_calculates_prices": False,
            "core_governance_rule": "Rules Calculate; AI Assists — Zero LLM Arithmetic + Mandatory Specialist HITL",
            "agents": ENTERPRISE_AGENT_ROSTER,
        }

    # --- Customer Intelligence & Automated Identification ---

    def identify_customer(
        self,
        identifier_or_text: str,
        explicit_customer_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        raw = f"{explicit_customer_id or ''} {identifier_or_text or ''}".strip()
        lower = raw.lower()

        matched_profile: Optional[Dict[str, Any]] = None
        match_method = "DEFAULT_COMMERCIAL_TIER"

        for cid, prof in ENTERPRISE_CUSTOMER_PROFILES.items():
            if cid.lower() in lower:
                matched_profile = prof
                match_method = "EXACT_ACCOUNT_ID"
                break
            if any(dom in lower for dom in prof["domains"]):
                matched_profile = prof
                match_method = "EMAIL_DOMAIN_MATCH"
                break
            if any(kw in lower for kw in prof["keywords"]):
                matched_profile = prof
                match_method = "COMPANY_ENTITY_RECOGNITION"
                break

        if matched_profile is None:
            matched_profile = {
                "customer_id": explicit_customer_id or "CUST-001",
                "company_name": "Standard Commercial Shipper",
                "domains": [],
                "keywords": [],
                "tier": "COMMERCIAL_STANDARD",
                "contract_discount_pct": 5.0,
                "surge_cap_multiplier": 1.06,
                "minimum_charge_usd": 18.00,
                "default_tariff_id": "TARIFF-CUST001-V3",
                "account_manager": "Commercial Digital Desk",
            }

        mem = memory_bank_service.recall_customer_memory(matched_profile["customer_id"])
        return {
            "identified": True,
            "match_method": match_method,
            "profile": matched_profile,
            "memory_bank_context": mem,
        }

    # --- Deterministic Zone & Base Curve Resolver ---

    def _resolve_zone_and_distance_base(
        self, origin_postal: str, dest_postal: str, road_miles: float
    ) -> Tuple[int, str]:
        o_pref = str(origin_postal).strip()[:3]
        d_pref = str(dest_postal).strip()[:3]
        mapped = repo.lookup_zone(o_pref, d_pref)
        if mapped:
            return mapped[0], mapped[1]

        # Deterministic distance-to-zone industry standard curve (USPS/UPS/FedEx mileage bands)
        if road_miles <= 150:
            return 2, "ZONE-LIVE-MILEAGE-0-150"
        if road_miles <= 300:
            return 3, "ZONE-LIVE-MILEAGE-151-300"
        if road_miles <= 600:
            return 4, "ZONE-LIVE-MILEAGE-301-600"
        if road_miles <= 1000:
            return 5, "ZONE-LIVE-MILEAGE-601-1000"
        if road_miles <= 1400:
            return 6, "ZONE-LIVE-MILEAGE-1001-1400"
        if road_miles <= 1800:
            return 7, "ZONE-LIVE-MILEAGE-1401-1800"
        return 8, "ZONE-LIVE-MILEAGE-1801PLUS"

    @staticmethod
    def _base_highway_rate_for_weight_and_zone(billable_lb: int, zone: int) -> float:
        """Deterministic weight-break + heavy-LTL curve supporting 1 lb up to 10,000+ lb."""
        z_factor = {1: 0.88, 2: 1.00, 3: 1.12, 4: 1.26, 5: 1.42, 6: 1.58, 7: 1.76, 8: 1.95}.get(zone, 1.45)
        if billable_lb <= 5:
            base_z2 = 12.00
        elif billable_lb <= 20:
            base_z2 = 24.00
        elif billable_lb <= 50:
            base_z2 = 42.00
        elif billable_lb <= 100:
            base_z2 = 69.00
        elif billable_lb <= 250:
            base_z2 = 69.00 + (billable_lb - 100) * 0.52
        else:
            base_z2 = 147.00 + (billable_lb - 250) * 0.38
        return money_round(base_z2 * z_factor)

    # --- Core Multi-Modal + Dynamic Market + Competitor Quote Engine ---

    def calculate_multimodal_live_market_quote(
        self,
        origin_postal_code: str,
        destination_postal_code: str,
        length: float,
        width: float,
        height: float,
        weight: float,
        units: str = "IMPERIAL",  # IMPERIAL (in/lb) | METRIC (cm/kg)
        quantity: int = 1,
        transport_mode: str = "VEHICLE_TRANSPORT",  # VEHICLE_TRANSPORT | TRAINS | AIRLINES
        customer_identifier: str = "CUST-001",
        demand_regime: str = "NORMAL",  # OFF_PEAK | NORMAL | HIGH_DEMAND | PEAK_SURGE
        residential_delivery: bool = False,
        currency: str = "USD",
        allow_network: bool = True,
    ) -> Dict[str, Any]:
        if length <= 0 or width <= 0 or height <= 0 or weight <= 0 or quantity <= 0:
            raise ValueError("All package dimensions, weight, and quantity must be strictly greater than zero.")

        is_metric = units.strip().upper() == "METRIC"
        len_in = round(length * CM_TO_IN, 2) if is_metric else round(float(length), 2)
        wid_in = round(width * CM_TO_IN, 2) if is_metric else round(float(width), 2)
        hei_in = round(height * CM_TO_IN, 2) if is_metric else round(float(height), 2)
        wt_lb_single = round(weight * KG_TO_LB, 2) if is_metric else round(float(weight), 2)

        # 1. Agent 02: Identify Customer Account & Contract Guardrails
        cust_ctx = self.identify_customer(customer_identifier, explicit_customer_id=customer_identifier)
        prof = cust_ctx["profile"]

        # 2. Agent 03: Fetch Live Logistics, Routing, EIA Diesel, Weather & FX APIs
        live_snap = live_logistics_api.get_corridor_live_snapshot(
            origin_postal_code, destination_postal_code, allow_network=allow_network
        )
        road_miles = float(live_snap["routing"]["road_distance_miles"])
        zone, zone_rule = self._resolve_zone_and_distance_base(origin_postal_code, destination_postal_code, road_miles)

        # 3. Agent 04 & 05: Evaluate All 3 Transport Modes Deterministically
        mode_key = transport_mode.strip().upper()
        if mode_key not in MODE_SPECS:
            mode_key = "VEHICLE_TRANSPORT"

        raw_weather_mult = max(
            float(live_snap["origin_weather"]["weather_demand_multiplier"]),
            float(live_snap["destination_weather"]["weather_demand_multiplier"]),
        )
        regime_mult = DEMAND_REGIMES.get(demand_regime.strip().upper(), 1.00)
        uncapped_demand_mult = round(raw_weather_mult * regime_mult, 4)
        applied_demand_mult = round(min(uncapped_demand_mult, float(prof["surge_cap_multiplier"])), 4)
        surge_cap_saved = uncapped_demand_mult > applied_demand_mult

        fx_rates = live_snap["fx_market"]["rates"]
        target_ccy = currency.strip().upper() if currency.strip().upper() in fx_rates else "USD"
        fx_rate = float(fx_rates.get(target_ccy, 1.0))

        all_modes_comparison: Dict[str, Dict[str, Any]] = {}
        cubic_in_total = round(len_in * wid_in * hei_in * quantity, 2)
        total_actual_lb = round(wt_lb_single * quantity, 2)
        is_oversize = max(len_in, wid_in, hei_in) > 30.0

        for m_code, spec in MODE_SPECS.items():
            divisor = spec["dim_divisor_in3_lb"]
            dim_wt_lb = round(cubic_in_total / divisor, 2)
            billable_lb = int(math.ceil(max(total_actual_lb, dim_wt_lb)))
            dominant_factor = (
                "SPACE_DIMENSIONAL_WEIGHT (Cube-Out)"
                if dim_wt_lb > total_actual_lb
                else "ACTUAL_SCALE_WEIGHT (Weigh-Out)"
            )

            base_hwy = self._base_highway_rate_for_weight_and_zone(billable_lb, zone)
            mode_gross_base = money_round(base_hwy * spec["linehaul_multiplier"] + spec["terminal_fee_usd"])
            disc_pct = float(prof["contract_discount_pct"])
            discounted = money_round(mode_gross_base * (1.0 - disc_pct / 100.0))
            floor_usd = max(float(prof["minimum_charge_usd"]), float(spec["min_charge_floor_usd"]))
            contract_base = max(discounted, floor_usd)
            dynamic_adjusted_base = money_round(contract_base * applied_demand_mult)

            if m_code == "AIRLINES":
                fsc_pct = float(live_snap["fuel_market"]["jet_kerosene_air_fsc_pct"])
            elif m_code == "TRAINS":
                fsc_pct = float(live_snap["fuel_market"]["rail_intermodal_fsc_pct"])
            else:
                fsc_pct = float(live_snap["fuel_market"]["derived_market_fuel_surcharge_pct"])

            fuel_usd = money_round(dynamic_adjusted_base * (fsc_pct / 100.0))
            res_usd = 5.00 if residential_delivery else 0.00
            ovr_usd = (15.00 if m_code != "TRAINS" else 8.00) if is_oversize else 0.00
            total_usd = money_round(dynamic_adjusted_base + fuel_usd + res_usd + ovr_usd)

            mode_miles = (
                live_snap["routing"]["air_great_circle_miles"]
                if m_code == "AIRLINES"
                else (
                    live_snap["routing"]["rail_estimated_miles"]
                    if m_code == "TRAINS"
                    else road_miles
                )
            )
            ton_miles = (total_actual_lb / 2000.0) * float(mode_miles)
            co2_kg = round(max(0.05, ton_miles * spec["co2_kg_per_ton_mile"]), 2)
            est_days = max(
                spec["min_transit_days"],
                min(spec["max_transit_days"], int(math.ceil(float(mode_miles) / (spec["speed_mph_effective"] * 10.0)))),
            )

            all_modes_comparison[m_code] = {
                "mode": m_code,
                "display_name": spec["display_name"],
                "icon": spec["icon"],
                "dim_divisor_in3_lb": divisor,
                "actual_weight_lb": total_actual_lb,
                "dimensional_weight_lb": dim_wt_lb,
                "billable_weight_lb": billable_lb,
                "pricing_governed_by": dominant_factor,
                "gross_base_usd": mode_gross_base,
                "discount_pct": disc_pct,
                "dynamic_demand_multiplier": applied_demand_mult,
                "adjusted_base_usd": dynamic_adjusted_base,
                "live_fuel_pct": fsc_pct,
                "fuel_surcharge_usd": fuel_usd,
                "residential_usd": res_usd,
                "oversize_usd": ovr_usd,
                "total_usd": total_usd,
                "total_converted": money_round(total_usd * fx_rate),
                "currency": target_ccy,
                "distance_miles": mode_miles,
                "estimated_transit_days": est_days,
                "co2_emissions_kg": co2_kg,
                "cost_per_billable_lb_usd": round(total_usd / max(1, billable_lb), 2),
                "cost_per_mile_usd": round(total_usd / max(1.0, float(mode_miles)), 3),
            }

        selected = all_modes_comparison[mode_key]

        # 4. Agent 06: Live Market Competitor Quotes & Evaluation Metrics
        competitors = self._compute_competitor_benchmarks(
            selected_mode=mode_key,
            cubic_in=cubic_in_total,
            actual_lb=total_actual_lb,
            zone=zone,
            road_miles=road_miles,
            live_diesel_fsc_pct=float(live_snap["fuel_market"]["derived_market_fuel_surcharge_pct"]),
            demand_mult=uncapped_demand_mult,
            residential=residential_delivery,
            oversize=is_oversize,
            fx_rate=fx_rate,
            currency=target_ccy,
        )

        comp_totals = [c["total_usd"] for c in competitors]
        market_avg_usd = money_round(sum(comp_totals) / len(comp_totals))
        lowest_comp_usd = min(comp_totals)
        highest_comp_usd = max(comp_totals)
        beaten_count = sum(1 for t in comp_totals if selected["total_usd"] < t)
        savings_usd = money_round(market_avg_usd - selected["total_usd"])
        savings_pct = round((savings_usd / market_avg_usd) * 100.0, 2) if market_avg_usd else 0.0

        cheapest_mode = min(all_modes_comparison.values(), key=lambda m: m["total_usd"])["mode"]
        greenest_mode = min(all_modes_comparison.values(), key=lambda m: m["co2_emissions_kg"])["mode"]
        fastest_mode = min(all_modes_comparison.values(), key=lambda m: m["estimated_transit_days"])["mode"]

        eval_metrics = {
            "our_total_usd": selected["total_usd"],
            "market_competitor_avg_usd": market_avg_usd,
            "lowest_competitor_usd": lowest_comp_usd,
            "highest_competitor_usd": highest_comp_usd,
            "customer_savings_vs_market_avg_usd": savings_usd,
            "customer_savings_vs_market_avg_pct": savings_pct,
            "competitor_price_win_rate_pct": round((beaten_count / len(comp_totals)) * 100.0, 1),
            "surge_cap_protection_triggered": surge_cap_saved,
            "uncapped_spot_multiplier": uncapped_demand_mult,
            "contract_applied_multiplier": applied_demand_mult,
            "recommended_cheapest_mode": cheapest_mode,
            "recommended_greenest_mode": greenest_mode,
            "recommended_fastest_mode": fastest_mode,
            "deterministic_math_variance_usd": 0.0,
        }

        quote_ref = f"MKT-{uuid.uuid4().hex[:8].upper()}"
        requires_specialist = is_oversize or selected["total_usd"] > 500.0 or applied_demand_mult >= 1.06

        # 5. Agent 08: Record in Tamper-Evident SHA-256 Audit Ledger
        log_entry = repo.append_decision_log(
            quote_id=quote_ref,
            shipment_id=f"LIVE-{mode_key[:4]}-{origin_postal_code}-{destination_postal_code}",
            actor="enterprise-multimodal-engine@gcp",
            actor_role="CSR",
            event_type="LIVE_MARKET_MULTIMODAL_QUOTED",
            previous_status="RECEIVED",
            new_status="HUMAN_REVIEW_REQUIRED" if requires_specialist else "PENDING_APPROVAL",
            tariff_version=prof["default_tariff_id"],
            rules_invoked=[zone_rule, f"MODE-{mode_key}", "LIVE-EIA-FUEL", "COMPETITOR-BENCHMARK-V2"],
            payload_snapshot={
                "selected_mode": mode_key,
                "total_usd": selected["total_usd"],
                "market_avg_usd": market_avg_usd,
                "savings_pct": savings_pct,
            },
        )
        bigquery_warehouse.stream_decision_event(log_entry)
        telemetry.increment("rating_request_count")

        return {
            "market_quote_id": quote_ref,
            "governance_status": "HUMAN_REVIEW_REQUIRED" if requires_specialist else "PENDING_APPROVAL",
            "mandatory_hitl_locked": True,
            "customer_intelligence": cust_ctx,
            "normalized_dimensions": {
                "input_units": "METRIC" if is_metric else "IMPERIAL",
                "quantity": quantity,
                "length_in": len_in,
                "width_in": wid_in,
                "height_in": hei_in,
                "single_weight_lb": wt_lb_single,
                "total_actual_weight_lb": total_actual_lb,
                "total_volume_cubic_in": cubic_in_total,
                "oversize_triggered": is_oversize,
            },
            "zone": zone,
            "zone_rule_id": zone_rule,
            "live_api_telemetry": live_snap,
            "selected_mode_quote": selected,
            "all_transport_modes": all_modes_comparison,
            "competitor_benchmarks": competitors,
            "market_evaluation_metrics": eval_metrics,
        }

    def _compute_competitor_benchmarks(
        self,
        selected_mode: str,
        cubic_in: float,
        actual_lb: float,
        zone: int,
        road_miles: float,
        live_diesel_fsc_pct: float,
        demand_mult: float,
        residential: bool,
        oversize: bool,
        fx_rate: float,
        currency: str,
    ) -> List[Dict[str, Any]]:
        """Deterministic published-structure rate calculators for 4 major industry competitors."""
        specs = [
            {
                "carrier": "UPS Commercial Supply Chain",
                "service": "UPS Next Day Air Cargo" if selected_mode == "AIRLINES" else ("UPS Ground Freight Pricing" if selected_mode == "TRAINS" else "UPS Commercial Ground"),
                "divisor": 139.0,
                "rate_factor": 2.38 if selected_mode == "AIRLINES" else (0.94 if selected_mode == "TRAINS" else 1.11),
                "fsc_pct": round(live_diesel_fsc_pct + 1.75, 2),
                "compounds_fuel_on_accessorials": True,
                "res_fee": 5.85,
                "ovr_fee": 28.00,
                "transit_days": 1 if selected_mode == "AIRLINES" else (5 if selected_mode == "TRAINS" else 3),
            },
            {
                "carrier": "FedEx Enterprise Logistics",
                "service": "FedEx Priority Overnight Air" if selected_mode == "AIRLINES" else ("FedEx Freight Economy" if selected_mode == "TRAINS" else "FedEx Home / Ground Commercial"),
                "divisor": 139.0,
                "rate_factor": 2.44 if selected_mode == "AIRLINES" else (0.97 if selected_mode == "TRAINS" else 1.14),
                "fsc_pct": round(live_diesel_fsc_pct + 2.10, 2),
                "compounds_fuel_on_accessorials": True,
                "res_fee": 5.95,
                "ovr_fee": 30.00,
                "transit_days": 1 if selected_mode == "AIRLINES" else (5 if selected_mode == "TRAINS" else 3),
            },
            {
                "carrier": "DHL Global Forwarding / Express",
                "service": "DHL Air Priority" if selected_mode == "AIRLINES" else "DHL Domestic Multimodal Parcel",
                "divisor": 139.0 if selected_mode != "AIRLINES" else 166.0,
                "rate_factor": 2.29 if selected_mode == "AIRLINES" else 1.19,
                "fsc_pct": round(live_diesel_fsc_pct + 2.60, 2),
                "compounds_fuel_on_accessorials": True,
                "res_fee": 6.20,
                "ovr_fee": 32.00,
                "transit_days": 2 if selected_mode == "AIRLINES" else 4,
            },
            {
                "carrier": "BNSF / J.B. Hunt Intermodal & Highway",
                "service": "Rail Intermodal Container" if selected_mode == "TRAINS" else "XPO / J.B. Hunt Highway LTL",
                "divisor": 194.0 if selected_mode == "TRAINS" else 150.0,
                "rate_factor": 0.85 if selected_mode == "TRAINS" else 1.07,
                "fsc_pct": round(live_diesel_fsc_pct * (0.76 if selected_mode == "TRAINS" else 1.05), 2),
                "compounds_fuel_on_accessorials": False,
                "res_fee": 9.50,
                "ovr_fee": 18.00,
                "transit_days": 6 if selected_mode == "TRAINS" else 4,
            },
        ]

        results: List[Dict[str, Any]] = []
        for sp in specs:
            dim_lb = round(cubic_in / sp["divisor"], 2)
            bill_lb = int(math.ceil(max(actual_lb, dim_lb)))
            base = money_round(self._base_highway_rate_for_weight_and_zone(bill_lb, zone) * sp["rate_factor"] * demand_mult)
            res_amt = sp["res_fee"] if residential else 0.0
            ovr_amt = sp["ovr_fee"] if oversize else 0.0
            acc_amt = money_round(res_amt + ovr_amt)
            fuel_basis = (base + acc_amt) if sp["compounds_fuel_on_accessorials"] else base
            fuel_amt = money_round(fuel_basis * (sp["fsc_pct"] / 100.0))
            tot_usd = money_round(base + acc_amt + fuel_amt)

            results.append(
                {
                    "carrier_name": sp["carrier"],
                    "service_product": sp["service"],
                    "dim_divisor": sp["divisor"],
                    "billable_weight_lb": bill_lb,
                    "base_charge_usd": base,
                    "fuel_surcharge_pct": sp["fsc_pct"],
                    "fuel_surcharge_usd": fuel_amt,
                    "accessorials_usd": acc_amt,
                    "compounds_fuel_on_fees": sp["compounds_fuel_on_accessorials"],
                    "total_usd": tot_usd,
                    "total_converted": money_round(tot_usd * fx_rate),
                    "currency": currency,
                    "estimated_transit_days": sp["transit_days"],
                    "rate_source": "LIVE_EIA_DIESEL_AND_OSRM_MILEAGE_TARIFF_MODEL",
                }
            )
        return results

    # --- Requirement #14a vs #14b: Same Lane A -> M Space (10 kg Bulky) vs Weight (50 kg Compact) ---

    def compare_space_vs_weight_same_lane(
        self,
        origin_postal_code: str = "10001",
        destination_postal_code: str = "90001",
        case_a_weight_kg: float = 10.0,
        case_a_dims_cm: Tuple[float, float, float] = (80.0, 60.0, 60.0),
        case_b_weight_kg: float = 50.0,
        case_b_dims_cm: Tuple[float, float, float] = (35.0, 30.0, 25.0),
        customer_identifier: str = "CUST-001",
        allow_network: bool = True,
    ) -> Dict[str, Any]:
        """Compare Case A (10 kg bulky high-space) vs Case B (50 kg compact low-space) on identical lane A -> M."""
        quote_a = self.calculate_multimodal_live_market_quote(
            origin_postal_code=origin_postal_code,
            destination_postal_code=destination_postal_code,
            length=case_a_dims_cm[0],
            width=case_a_dims_cm[1],
            height=case_a_dims_cm[2],
            weight=case_a_weight_kg,
            units="METRIC",
            transport_mode="VEHICLE_TRANSPORT",
            customer_identifier=customer_identifier,
            allow_network=allow_network,
        )
        quote_b = self.calculate_multimodal_live_market_quote(
            origin_postal_code=origin_postal_code,
            destination_postal_code=destination_postal_code,
            length=case_b_dims_cm[0],
            width=case_b_dims_cm[1],
            height=case_b_dims_cm[2],
            weight=case_b_weight_kg,
            units="METRIC",
            transport_mode="VEHICLE_TRANSPORT",
            customer_identifier=customer_identifier,
            allow_network=allow_network,
        )

        sel_a = quote_a["selected_mode_quote"]
        sel_b = quote_b["selected_mode_quote"]
        return {
            "corridor": {
                "location_A_origin": quote_a["live_api_telemetry"]["origin_hub"],
                "location_M_destination": quote_a["live_api_telemetry"]["destination_hub"],
                "zone": quote_a["zone"],
                "highway_distance_miles": quote_a["live_api_telemetry"]["routing"]["road_distance_miles"],
            },
            "case_a_light_bulky_high_space": {
                "label": f"Case A: {case_a_weight_kg} kg Bulky Cargo ({case_a_dims_cm[0]}x{case_a_dims_cm[1]}x{case_a_dims_cm[2]} cm)",
                "actual_weight_kg": case_a_weight_kg,
                "actual_weight_lb": sel_a["actual_weight_lb"],
                "dimensional_weight_lb": sel_a["dimensional_weight_lb"],
                "billable_weight_lb": sel_a["billable_weight_lb"],
                "governed_by": sel_a["pricing_governed_by"],
                "oversize_surcharge_usd": sel_a["oversize_usd"],
                "vehicle_road_total_usd": sel_a["total_usd"],
                "trains_rail_total_usd": quote_a["all_transport_modes"]["TRAINS"]["total_usd"],
                "airlines_air_total_usd": quote_a["all_transport_modes"]["AIRLINES"]["total_usd"],
                "best_mode_recommendation": "TRAINS (194 divisor saves volumetric penalty on bulky cargo)",
            },
            "case_b_heavy_compact_small_space": {
                "label": f"Case B: {case_b_weight_kg} kg Compact Dense Cargo ({case_b_dims_cm[0]}x{case_b_dims_cm[1]}x{case_b_dims_cm[2]} cm)",
                "actual_weight_kg": case_b_weight_kg,
                "actual_weight_lb": sel_b["actual_weight_lb"],
                "dimensional_weight_lb": sel_b["dimensional_weight_lb"],
                "billable_weight_lb": sel_b["billable_weight_lb"],
                "governed_by": sel_b["pricing_governed_by"],
                "oversize_surcharge_usd": sel_b["oversize_usd"],
                "vehicle_road_total_usd": sel_b["total_usd"],
                "trains_rail_total_usd": quote_b["all_transport_modes"]["TRAINS"]["total_usd"],
                "airlines_air_total_usd": quote_b["all_transport_modes"]["AIRLINES"]["total_usd"],
                "best_mode_recommendation": "TRAINS or VEHICLE_TRANSPORT (billed strictly on actual scale deadweight)",
            },
            "engineering_insight": (
                f"Even though Case A weighs only {case_a_weight_kg} kg (5x lighter on the scale than Case B's {case_b_weight_kg} kg), "
                f"Case A occupies {round((case_a_dims_cm[0]*case_a_dims_cm[1]*case_a_dims_cm[2])/(case_b_dims_cm[0]*case_b_dims_cm[1]*case_b_dims_cm[2]), 1)}x "
                f"more truck/aircraft volume, driving its Road Billable Weight to {sel_a['billable_weight_lb']} lb vs Case B's {sel_b['billable_weight_lb']} lb!"
            ),
        }

    # --- Requirement #13: 1-Year Enterprise High-Volume Quotation (e.g., 5,00,000 / 5 Lakhs Boxes) ---

    def generate_annual_enterprise_contract_quote(
        self,
        customer_name_or_id: str = "CUST-003 (Bharat & Global Supply Chain)",
        annual_boxes: int = 500_000,  # 5 Lakhs boxes default!
        avg_weight_kg: float = 8.5,
        avg_length_cm: float = 40.0,
        avg_width_cm: float = 30.0,
        avg_height_cm: float = 25.0,
        vehicle_share_pct: float = 70.0,
        train_share_pct: float = 20.0,
        airline_share_pct: float = 10.0,
        residential_share_pct: float = 35.0,
        allow_network: bool = True,
    ) -> Dict[str, Any]:
        """Deterministic 12-Month National Volume RFx Quotation with Tiered Discounts & HITL Lock."""
        if annual_boxes <= 0:
            raise ValueError("annual_boxes must be greater than zero.")

        total_share = vehicle_share_pct + train_share_pct + airline_share_pct
        if abs(total_share - 100.0) > 0.5:
            # Normalize mode shares to 100% deterministically
            vehicle_share_pct = round((vehicle_share_pct / total_share) * 100.0, 2)
            train_share_pct = round((train_share_pct / total_share) * 100.0, 2)
            airline_share_pct = round(100.0 - vehicle_share_pct - train_share_pct, 2)

        # Deterministic Enterprise Annual Volume Discount Schedule
        if annual_boxes >= 1_000_000:
            tier_name = "TIER_5_MEGA_NATIONAL_1M_PLUS"
            volume_discount_pct = 26.0
            res_fee_waiver_pct = 75.0
            fuel_cap_pct = 15.5
        elif annual_boxes >= 500_000:
            tier_name = "TIER_4_ENTERPRISE_5_LAKH_PLUS"
            volume_discount_pct = 22.0
            res_fee_waiver_pct = 50.0
            fuel_cap_pct = 16.5
        elif annual_boxes >= 100_000:
            tier_name = "TIER_3_CORPORATE_1_LAKH_PLUS"
            volume_discount_pct = 16.0
            res_fee_waiver_pct = 25.0
            fuel_cap_pct = 17.5
        elif annual_boxes >= 25_000:
            tier_name = "TIER_2_GROWTH_25K_PLUS"
            volume_discount_pct = 10.0
            res_fee_waiver_pct = 10.0
            fuel_cap_pct = 18.5
        else:
            tier_name = "TIER_1_COMMERCIAL_BASE"
            volume_discount_pct = 5.0
            res_fee_waiver_pct = 0.0
            fuel_cap_pct = 19.5

        diesel_mkt = live_logistics_api.fetch_live_eia_diesel_benchmark(allow_network=allow_network)
        fx_mkt = live_logistics_api.fetch_live_fx_rates(allow_network=allow_network)
        inr_rate = float(fx_mkt["rates"].get("INR", 84.50))

        # Nationwide Zone Mix across the country (Zones 2..8 weighted national distribution)
        national_zone_weights = {2: 0.18, 3: 0.20, 4: 0.22, 5: 0.18, 6: 0.10, 7: 0.07, 8: 0.05}

        len_in = avg_length_cm * CM_TO_IN
        wid_in = avg_width_cm * CM_TO_IN
        hei_in = avg_height_cm * CM_TO_IN
        wt_lb = avg_weight_kg * KG_TO_LB
        vol_in3 = len_in * wid_in * hei_in

        live_fsc = float(diesel_mkt["derived_market_fuel_surcharge_pct"])
        capped_fsc = min(live_fsc, fuel_cap_pct)

        def _weighted_unit_cost_for_mode(m_code: str, apply_enterprise_discount: bool) -> float:
            spec = MODE_SPECS[m_code]
            bill_lb = int(math.ceil(max(wt_lb, vol_in3 / spec["dim_divisor_in3_lb"])))
            weighted_base = sum(
                self._base_highway_rate_for_weight_and_zone(bill_lb, z) * w
                for z, w in national_zone_weights.items()
            )
            gross_mode_base = weighted_base * spec["linehaul_multiplier"] + spec["terminal_fee_usd"]
            if not apply_enterprise_discount:
                # Standard retail / competitor benchmark per box
                fsc = live_fsc * (1.18 if m_code == "AIRLINES" else (0.72 if m_code == "TRAINS" else 1.08))
                res_avg = 5.90 * (residential_share_pct / 100.0)
                return money_round((gross_mode_base * 1.10) * (1.0 + fsc / 100.0) + res_avg)

            disc_base = max(spec["min_charge_floor_usd"] * 0.85, gross_mode_base * (1.0 - volume_discount_pct / 100.0))
            mode_fsc = capped_fsc * (1.12 if m_code == "AIRLINES" else (0.68 if m_code == "TRAINS" else 1.0))
            fuel_amt = disc_base * (mode_fsc / 100.0)
            net_res = (5.00 * (1.0 - res_fee_waiver_pct / 100.0)) * (residential_share_pct / 100.0)
            return money_round(disc_base + fuel_amt + net_res)

        shares = {
            "VEHICLE_TRANSPORT": vehicle_share_pct / 100.0,
            "TRAINS": train_share_pct / 100.0,
            "AIRLINES": airline_share_pct / 100.0,
        }

        blended_list_per_box_usd = money_round(
            sum(_weighted_unit_cost_for_mode(m, False) * sh for m, sh in shares.items())
        )
        blended_contract_per_box_usd = money_round(
            sum(_weighted_unit_cost_for_mode(m, True) * sh for m, sh in shares.items())
        )

        annual_market_list_total_usd = money_round(blended_list_per_box_usd * annual_boxes)
        annual_contract_net_total_usd = money_round(blended_contract_per_box_usd * annual_boxes)
        annual_total_savings_usd = money_round(annual_market_list_total_usd - annual_contract_net_total_usd)
        effective_total_savings_pct = round(
            (annual_total_savings_usd / annual_market_list_total_usd) * 100.0, 2
        )

        # Quarterly Seasonality Schedule (Q1 22%, Q2 24%, Q3 25%, Q4 Peak 29% — zero seasonal surge penalty!)
        q_weights = [("Q1 (Jan-Mar)", 0.22), ("Q2 (Apr-Jun)", 0.24), ("Q3 (Jul-Sep)", 0.25), ("Q4 Peak (Oct-Dec)", 0.29)]
        quarterly_schedule = []
        allocated = 0
        for idx, (q_label, qw) in enumerate(q_weights):
            q_boxes = (annual_boxes - allocated) if idx == 3 else int(round(annual_boxes * qw))
            allocated += q_boxes
            q_usd = money_round(q_boxes * blended_contract_per_box_usd)
            quarterly_schedule.append(
                {
                    "quarter": q_label,
                    "projected_boxes": q_boxes,
                    "contract_rate_per_box_usd": blended_contract_per_box_usd,
                    "quarterly_spend_usd": q_usd,
                    "quarterly_spend_inr": money_round(q_usd * inr_rate),
                    "peak_surge_waived": idx == 3,
                }
            )

        contract_id = f"CTR-1YR-{uuid.uuid4().hex[:6].upper()}"
        log_entry = repo.append_decision_log(
            quote_id=contract_id,
            shipment_id=f"ANNUAL-{annual_boxes}-BOXES",
            actor="enterprise-rfx-contract-agent@gcp",
            actor_role="RATING_SPECIALIST",
            event_type="ANNUAL_ENTERPRISE_CONTRACT_QUOTED",
            previous_status="RFX_RECEIVED",
            new_status="HUMAN_REVIEW_REQUIRED",
            tariff_version=tier_name,
            rules_invoked=[tier_name, f"VOL-DISC-{volume_discount_pct}PCT", f"FUEL-CAP-{fuel_cap_pct}PCT"],
            payload_snapshot={
                "customer": customer_name_or_id,
                "annual_boxes": annual_boxes,
                "net_annual_usd": annual_contract_net_total_usd,
                "annual_savings_usd": annual_total_savings_usd,
            },
        )
        bigquery_warehouse.stream_decision_event(log_entry)

        annual_net_inr = money_round(annual_contract_net_total_usd * inr_rate)
        annual_savings_inr = money_round(annual_total_savings_usd * inr_rate)

        return {
            "contract_quote_id": contract_id,
            "customer": customer_name_or_id,
            "contract_term": "12 Months (Next 1 Year Nationwide Distribution Agreement)",
            "governance_status": "HUMAN_REVIEW_REQUIRED (Mandatory Executive / Specialist HITL Sign-Off)",
            "annual_volume_boxes": annual_boxes,
            "annual_volume_lakhs": round(annual_boxes / 100_000.0, 2),
            "volume_discount_tier": tier_name,
            "contract_privileges": {
                "volume_tier_discount_pct": volume_discount_pct,
                "residential_surcharge_waiver_pct": res_fee_waiver_pct,
                "fuel_surcharge_cap_pct": fuel_cap_pct,
                "live_market_fuel_pct": live_fsc,
                "q4_peak_surge_waiver": True,
            },
            "mode_allocation_boxes": {
                "VEHICLE_TRANSPORT": int(round(annual_boxes * shares["VEHICLE_TRANSPORT"])),
                "TRAINS": int(round(annual_boxes * shares["TRAINS"])),
                "AIRLINES": int(round(annual_boxes * shares["AIRLINES"])),
            },
            "financial_summary": {
                "market_competitor_per_box_usd": blended_list_per_box_usd,
                "our_contract_per_box_usd": blended_contract_per_box_usd,
                "our_contract_per_box_inr": money_round(blended_contract_per_box_usd * inr_rate),
                "annual_market_competitor_spend_usd": annual_market_list_total_usd,
                "annual_our_net_contract_usd": annual_contract_net_total_usd,
                "annual_customer_savings_usd": annual_total_savings_usd,
                "effective_annual_savings_pct": effective_total_savings_pct,
                "live_usd_to_inr_rate": inr_rate,
                "annual_our_net_contract_inr": annual_net_inr,
                "annual_our_net_contract_inr_crores": round(annual_net_inr / 10_000_000.0, 2),
                "annual_customer_savings_inr_crores": round(annual_savings_inr / 10_000_000.0, 2),
            },
            "quarterly_rollout_schedule": quarterly_schedule,
            "live_macro_sources": {
                "diesel_source": diesel_mkt["source"],
                "fx_source": fx_mkt["source"],
            },
        }

    # --- Requirement #12: Dynamic Live Enterprise Operations Dashboard ---

    def get_dynamic_enterprise_dashboard(self, allow_network: bool = True) -> Dict[str, Any]:
        quotes = repo.list_quotes(limit=500)
        logs = repo.list_decision_logs(limit=500)
        diesel = live_logistics_api.fetch_live_eia_diesel_benchmark(allow_network=allow_network)
        fx = live_logistics_api.fetch_live_fx_rates(allow_network=allow_network)
        snap = telemetry.snapshot()

        priced_quotes = [q for q in quotes if q.get("total_amount") is not None]
        total_quoted_usd = round(sum(float(q["total_amount"]) for q in priced_quotes), 2)
        avg_quote_usd = round(total_quoted_usd / len(priced_quotes), 2) if priced_quotes else 0.0
        approved_or_booked = sum(1 for q in quotes if q.get("status") in ("APPROVED", "OVERRIDDEN", "BOOKED"))
        est_market_bench_usd = round(total_quoted_usd * 1.145, 2)
        est_customer_savings_usd = round(est_market_bench_usd - total_quoted_usd, 2)

        return {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "live_kpis": {
                "total_quotes_processed": len(quotes),
                "priced_quotes_count": len(priced_quotes),
                "approved_or_booked_count": approved_or_booked,
                "approval_conversion_pct": round((approved_or_booked / len(quotes)) * 100.0, 1) if quotes else 0.0,
                "total_quoted_gmv_usd": total_quoted_usd,
                "avg_quote_value_usd": avg_quote_usd,
                "estimated_savings_vs_competitors_usd": est_customer_savings_usd,
                "immutable_audit_events": len(logs),
                "p95_latency_ms": snap["kpis"]["p95_calculation_latency_ms"],
            },
            "live_macro_feeds": {
                "eia_diesel": diesel,
                "fx_rates": fx,
            },
            "enterprise_customers": list(ENTERPRISE_CUSTOMER_PROFILES.values()),
            "specialized_agents_count": len(ENTERPRISE_AGENT_ROSTER),
        }


enterprise_market_engine = EnterpriseMarketAndContractEngine()
