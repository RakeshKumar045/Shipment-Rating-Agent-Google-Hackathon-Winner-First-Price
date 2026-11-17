"""Google Agent Development Kit (ADK) Native Agent Implementation (`google-adk`).

Provides a native Google ADK `Agent` (`root_agent`) wrapping the authoritative
Deterministic Python Rating Engine tools so the Shipment Rating Agent can run BOTH:
1. Inside our LangGraph + FastAPI Cloud Run Rating Workbench
2. Inside Google ADK (`adk web` / `InMemoryRunner` / Vertex AI Agent Engine)!
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

from app.config import get_settings
from app.models.schemas import PackageInput, ShipmentRequestInput
from app.services.data_repository import repo


def lookup_zone_tool(origin_postal_code: str, destination_postal_code: str) -> Dict[str, Any]:
    """Deterministically look up the shipping rating zone from 5-digit origin and destination postal codes."""
    o_pref = str(origin_postal_code).strip()[:3]
    d_pref = str(destination_postal_code).strip()[:3]
    found = repo.lookup_zone(o_pref, d_pref)
    if not found:
        return {"mapped": False, "origin_prefix": o_pref, "destination_prefix": d_pref, "status": "ZONE_NOT_FOUND"}
    return {"mapped": True, "zone": found[0], "rule_id": found[1], "origin_prefix": o_pref, "destination_prefix": d_pref}


def retrieve_customer_tariff_tool(customer_id: str = "CUST-001", service_level: str = "STANDARD") -> Dict[str, Any]:
    """Retrieve active versioned customer tariff, discount, minimum charge, divisor, and fuel surcharge."""
    tariffs = repo.get_customer_tariffs(customer_id=customer_id, service_level=service_level)
    return {
        "customer_id": customer_id,
        "service_level": service_level,
        "matching_tariff_count": len(tariffs),
        "tariffs": tariffs,
        "active_fuel_index": repo.get_active_fuel_index(),
    }


def calculate_deterministic_quote_tool(
    origin_postal_code: str,
    destination_postal_code: str,
    length_in: float,
    width_in: float,
    height_in: float,
    actual_weight_lb: float,
    customer_id: str = "CUST-001",
    service_level: str = "STANDARD",
    residential_delivery: bool = False,
    oversize_handling: bool = False,
) -> Dict[str, Any]:
    """Execute authoritative deterministic Python rating rules and create a quote pending Human-in-the-Loop approval."""
    from app.agent.workflow import orchestrator

    req = ShipmentRequestInput(
        customer_id=customer_id,
        origin_postal_code=origin_postal_code,
        destination_postal_code=destination_postal_code,
        service_level=service_level,
        residential_delivery=residential_delivery,
        oversize_handling=oversize_handling,
        packages=[
            PackageInput(
                length_in=length_in,
                width_in=width_in,
                height_in=height_in,
                actual_weight_lb=actual_weight_lb,
            )
        ],
    )
    quote = orchestrator.execute_structured_rating(req, actor="google-adk-agent@gcp", actor_role="CSR")
    return quote.model_dump(mode="json")


def get_decision_audit_log_tool(quote_id: str) -> Dict[str, Any]:
    """Retrieve SHA-256 hash-chained Decision Log entries for a rated quote."""
    logs = repo.list_decision_logs(quote_id=quote_id, limit=20)
    return {"quote_id": quote_id, "decision_logs": logs}


def recall_customer_memory_tool(customer_id: str = "CUST-001") -> Dict[str, Any]:
    """Recall cross-session customer preferences, frequent lanes & past specialist overrides from Vertex AI Agent Memory Bank."""
    from app.services.gcp_enterprise_services import memory_bank_service

    return memory_bank_service.recall_customer_memory(customer_id)


def hybrid_search_tariff_clauses_tool(query: str) -> Dict[str, Any]:
    """Run Hybrid ANN Vector + BM25 search across tariff rate cards, SLAs & policy clauses via Vertex AI Search & Vector Search."""
    from app.services.gcp_enterprise_services import hybrid_rag_service

    return hybrid_rag_service.search(query=query, top_k=4)


def multimodal_live_competitor_quote_tool(
    origin_postal_code: str,
    destination_postal_code: str,
    length: float,
    width: float,
    height: float,
    weight: float,
    units: str = "IMPERIAL",
    transport_mode: str = "VEHICLE_TRANSPORT",
    customer_identifier: str = "CUST-001",
) -> Dict[str, Any]:
    """Deterministically price Vehicle Road, Rail Trains & Airlines using live EIA Diesel/OSRM APIs and compare against UPS/FedEx/DHL."""
    from app.services.enterprise_market_engine import enterprise_market_engine

    return enterprise_market_engine.calculate_multimodal_live_market_quote(
        origin_postal_code=origin_postal_code,
        destination_postal_code=destination_postal_code,
        length=length,
        width=width,
        height=height,
        weight=weight,
        units=units,
        transport_mode=transport_mode,
        customer_identifier=customer_identifier,
    )


def annual_enterprise_contract_quote_tool(
    customer_name_or_id: str = "CUST-003",
    annual_boxes: int = 500000,
    avg_weight_kg: float = 8.5,
) -> Dict[str, Any]:
    """Generate deterministic 1-year nationwide high-volume quotation (e.g., 5,00,000 / 5 Lakh boxes) with volume tier discounts."""
    from app.services.enterprise_market_engine import enterprise_market_engine

    return enterprise_market_engine.generate_annual_enterprise_contract_quote(
        customer_name_or_id=customer_name_or_id,
        annual_boxes=annual_boxes,
        avg_weight_kg=avg_weight_kg,
    )


ADK_SYSTEM_INSTRUCTION = """You are the Shipment Rating Agent (Team TTLH) running on Google Cloud Vertex AI Agent Engine & Gemini 3.1.
STRICT OPERATING PRINCIPLES:
1. Rules calculate; AI assists: NEVER calculate dimensional weight, discounts, fuel surcharges, or totals yourself. ALWAYS call `calculate_deterministic_quote_tool`.
2. Missing data is never guessed: If any package dimension (length, width, height), weight, or postal code is missing or approximate, ask the user for the exact value before calling the calculation tool.
3. Context & Hybrid RAG: Use `recall_customer_memory_tool` for cross-session customer lane/override history and `hybrid_search_tariff_clauses_tool` for contract policy grounding.
4. Explainability: Cite every rule_id, tariff_id, tariff_version, and charge breakdown returned by the tool.
5. Mandatory Human-in-the-Loop: Remind the user that every quote starts in `PENDING_APPROVAL` or `HUMAN_REVIEW_REQUIRED` and requires Rating Specialist approval before carrier booking.
"""


def create_google_adk_agent() -> Optional[Any]:
    """Instantiate native `google.adk.agents.Agent` when `google-adk` is installed."""
    settings = get_settings()
    try:
        from google.adk.agents import Agent  # type: ignore

        return Agent(
            name="shipment_rating_adk_agent",
            model=settings.gemini_fast_model,
            description="Authoritative pre-booking parcel & freight Shipment Rating Agent with deterministic Python tools, Memory Bank, Hybrid RAG & mandatory HITL.",
            instruction=ADK_SYSTEM_INSTRUCTION,
            tools=[
                lookup_zone_tool,
                retrieve_customer_tariff_tool,
                calculate_deterministic_quote_tool,
                get_decision_audit_log_tool,
                recall_customer_memory_tool,
                hybrid_search_tariff_clauses_tool,
                multimodal_live_competitor_quote_tool,
                annual_enterprise_contract_quote_tool,
            ],
        )
    except Exception:
        return None


root_agent = create_google_adk_agent()


def get_adk_metadata() -> Dict[str, Any]:
    settings = get_settings()
    return {
        "adk_installed": root_agent is not None,
        "agent_engine_compatible": True,
        "agent_name": "shipment_rating_adk_agent",
        "model": settings.gemini_fast_model,
        "reasoning_model": settings.gemini_reasoning_model,
        "fallback_models": [settings.gemini_fallback_pro_model, settings.gemini_fallback_flash_model],
        "embedding_models_supported": [
            settings.gemini_embedding_model,
            "text-multilingual-embedding-002",
            "text-embedding-005",
        ],
        "tools_registered": [
            "lookup_zone_tool",
            "retrieve_customer_tariff_tool",
            "calculate_deterministic_quote_tool",
            "get_decision_audit_log_tool",
            "recall_customer_memory_tool",
            "hybrid_search_tariff_clauses_tool",
            "multimodal_live_competitor_quote_tool",
            "annual_enterprise_contract_quote_tool",
        ],
    }
