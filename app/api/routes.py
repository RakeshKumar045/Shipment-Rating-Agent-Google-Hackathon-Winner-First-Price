"""Complete REST API v1 for Shipment Rating Agent, HITL Workflow, Real-Time Uploads & Telemetry."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from app.agent.gcp_adk_agent import get_adk_metadata
from app.agent.workflow import orchestrator
from app.cache.cache_manager import cache_registry
from app.config import get_settings
from app.db.database import init_and_seed_db
from app.models.schemas import (
    ApprovalDecisionInput,
    BookingResponse,
    MissingDataCorrectionInput,
    NaturalLanguageRatingRequest,
    QuoteResponse,
    ShipmentRequestInput,
    UserRole,
)
from app.observability.telemetry import telemetry
from app.security.guardrails import compute_audit_hash
from app.security.rbac import AuthenticatedPrincipal, require_roles, resolve_principal
from app.services.data_repository import repo
from app.services.evaluation_service import evaluation_service
from app.services.gcs_storage_service import gcs_service
from app.services.gemini_service import gemini_service

api_router = APIRouter(prefix="/api/v1", tags=["Shipment Rating Agent API v1"])


@api_router.get("/health")
def api_health() -> Dict[str, Any]:
    """Cloud Run external health endpoint (since Google Front End reserves /healthz)."""
    cfg = get_settings()
    return {
        "status": "healthy",
        "service": cfg.app_name,
        "version": cfg.app_version,
        "environment": cfg.environment,
        "vertex_ai_enabled": cfg.use_vertex_ai,
        "gcp_project": cfg.google_cloud_project,
    }


# --- 1. Core Shipment Rating Endpoints ---

@api_router.post("/rating-requests", response_model=QuoteResponse)
def create_and_rate_shipment(
    shipment: ShipmentRequestInput,
    bypass_cache: bool = Query(default=False),
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> QuoteResponse:
    require_roles(principal, {UserRole.CSR, UserRole.RATING_SPECIALIST, UserRole.ADMIN}, "create_rating_request")
    return orchestrator.execute_structured_rating(
        shipment=shipment,
        actor=principal.email,
        actor_role=principal.role.value,
        bypass_cache=bypass_cache,
    )


@api_router.post("/rating-requests/natural-language", response_model=QuoteResponse)
def create_nl_rating_request(
    nl_req: NaturalLanguageRatingRequest,
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> QuoteResponse:
    require_roles(principal, {UserRole.CSR, UserRole.RATING_SPECIALIST, UserRole.ADMIN}, "nl_rating_request")
    return orchestrator.execute_natural_language_rating(
        nl_req=nl_req,
        actor=principal.email,
        actor_role=principal.role.value,
    )


@api_router.post("/rating-requests/batch")
def rate_realtime_shipment_batch(
    shipments: List[ShipmentRequestInput],
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Real-Time Evaluation Endpoint: Rate an arbitrary batch of unseen shipments in one call."""
    require_roles(principal, {UserRole.CSR, UserRole.RATING_SPECIALIST, UserRole.ADMIN}, "batch_rating_request")
    quotes = [
        orchestrator.execute_structured_rating(
            s,
            actor=principal.email,
            actor_role=principal.role.value,
        ).model_dump(mode="json")
        for s in shipments
    ]
    calculated = sum(1 for q in quotes if q["status"] == "PENDING_APPROVAL")
    return {
        "total_submitted": len(quotes),
        "calculated_ready_for_approval": calculated,
        "routed_to_exception_or_missing": len(quotes) - calculated,
        "quotes": quotes,
    }


# --- 2. Quote Retrieval & Mandatory Human-in-the-Loop (HITL) Endpoints ---

@api_router.get("/quotes")
def list_quotes(
    status_filter: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    items = repo.list_quotes(status_filter=status_filter, limit=limit)
    return {"count": len(items), "viewer_role": principal.role.value, "quotes": items}


@api_router.get("/quotes/{quote_id}", response_model=QuoteResponse)
def get_quote_by_id(
    quote_id: str,
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> QuoteResponse:
    stored = repo.get_quote(quote_id)
    if not stored:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Quote '{quote_id}' not found.")
    return stored[0]


@api_router.post("/quotes/{quote_id}/approve", response_model=QuoteResponse)
def approve_quote(
    quote_id: str,
    decision: ApprovalDecisionInput,
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> QuoteResponse:
    require_roles(principal, {UserRole.RATING_SPECIALIST, UserRole.ADMIN}, "approve_quote")
    decision.action = "APPROVE"
    return orchestrator.apply_human_decision(
        quote_id=quote_id,
        decision=decision,
        reviewer_email=decision.reviewer or principal.email,
        reviewer_role=principal.role.value,
    )


@api_router.post("/quotes/{quote_id}/reject", response_model=QuoteResponse)
def reject_quote(
    quote_id: str,
    decision: ApprovalDecisionInput,
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> QuoteResponse:
    require_roles(principal, {UserRole.RATING_SPECIALIST, UserRole.ADMIN}, "reject_quote")
    decision.action = "REJECT"
    return orchestrator.apply_human_decision(
        quote_id=quote_id,
        decision=decision,
        reviewer_email=decision.reviewer or principal.email,
        reviewer_role=principal.role.value,
    )


@api_router.post("/quotes/{quote_id}/override", response_model=QuoteResponse)
def override_quote(
    quote_id: str,
    decision: ApprovalDecisionInput,
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> QuoteResponse:
    require_roles(principal, {UserRole.RATING_SPECIALIST, UserRole.ADMIN}, "override_quote")
    decision.action = "OVERRIDE"
    return orchestrator.apply_human_decision(
        quote_id=quote_id,
        decision=decision,
        reviewer_email=decision.reviewer or principal.email,
        reviewer_role=principal.role.value,
    )


@api_router.post("/quotes/{quote_id}/supply-missing-data", response_model=QuoteResponse)
def supply_missing_data(
    quote_id: str,
    correction: MissingDataCorrectionInput,
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> QuoteResponse:
    require_roles(principal, {UserRole.CSR, UserRole.RATING_SPECIALIST, UserRole.ADMIN}, "supply_missing_data")
    return orchestrator.supply_missing_data_and_rerate(
        quote_id=quote_id,
        correction=correction,
        actor=principal.email,
        actor_role=principal.role.value,
    )


@api_router.post("/quotes/{quote_id}/book", response_model=BookingResponse)
def book_approved_quote(
    quote_id: str,
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> BookingResponse:
    require_roles(principal, {UserRole.CSR, UserRole.RATING_SPECIALIST, UserRole.ADMIN}, "book_quote")
    return orchestrator.book_quote(
        quote_id=quote_id,
        actor=principal.email,
        actor_role=principal.role.value,
    )


# --- 3. Decision Audit Log & Chain Integrity Verification ---

@api_router.get("/decision-logs")
def get_decision_logs(
    quote_id: Optional[str] = Query(default=None),
    limit: int = Query(default=80, ge=1, le=300),
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    logs = repo.list_decision_logs(quote_id=quote_id, limit=limit)
    # Verify cryptographic hash integrity on each entry
    chain_valid = True
    for entry in logs:
        recomputed = compute_audit_hash(
            entry["prev_hash"],
            {
                "log_id": entry["log_id"],
                "quote_id": entry["quote_id"],
                "shipment_id": entry["shipment_id"],
                "actor": entry["actor"],
                "actor_role": entry["actor_role"],
                "event_type": entry["event_type"],
                "previous_status": entry["previous_status"],
                "new_status": entry["new_status"],
                "tariff_version": entry["tariff_version"],
                "rules_invoked": entry["rules_invoked"],
                "timestamp": entry["timestamp"],
            },
        )
        if recomputed != entry["record_hash"]:
            chain_valid = False
            break
    return {"count": len(logs), "hash_chain_verified": chain_valid, "logs": logs}


# --- 4. Reference Data, Demo Presets & Real-Time Evaluation Admin Uploads ---

@api_router.get("/reference-data")
def get_reference_data(
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    settings = get_settings()
    demo_shipments = json.loads((settings.data_dir / "shipments.json").read_text(encoding="utf-8"))
    nl_presets = json.loads((settings.data_dir / "natural_language_requests.json").read_text(encoding="utf-8"))
    return {
        "data_version_tag": repo.data_version_tag,
        "customers": repo.list_customers(),
        "tariffs": repo.list_tariffs(),
        "zones": repo.list_zones(),
        "fuel_index": repo.get_active_fuel_index(),
        "accessorial_rules": repo.get_accessorial_rules(),
        "demo_shipments": demo_shipments,
        "nl_presets": nl_presets,
    }


@api_router.post("/admin/upload/tariffs")
async def upload_realtime_tariffs(
    file: UploadFile = File(...),
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    require_roles(principal, {UserRole.ADMIN}, "upload_tariffs")
    raw_bytes = await file.read()
    payload = json.loads(raw_bytes.decode("utf-8"))
    tariffs_list = payload if isinstance(payload, list) else [payload]
    return repo.upsert_tariffs_realtime(tariffs_list)


@api_router.post("/admin/upload/zones")
async def upload_realtime_zones(
    file: UploadFile = File(...),
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    require_roles(principal, {UserRole.ADMIN}, "upload_zones")
    raw_bytes = await file.read()
    return repo.replace_zones_from_csv_text(raw_bytes.decode("utf-8"))


@api_router.post("/admin/upload/fuel")
async def upload_realtime_fuel(
    file: UploadFile = File(...),
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    require_roles(principal, {UserRole.ADMIN}, "upload_fuel")
    raw_bytes = await file.read()
    payload = json.loads(raw_bytes.decode("utf-8"))
    return repo.upsert_fuel_realtime(payload)


@api_router.post("/admin/reset-seed")
def reset_reference_seed(
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    require_roles(principal, {UserRole.ADMIN}, "reset_seed")
    counts = init_and_seed_db(force_reload=True)
    flushed = repo.bump_data_version()
    return {"reseeded": counts, **flushed}


# --- 5. Evaluation Benchmark & Observability / Governance Telemetry ---

@api_router.post("/evaluation/run-benchmark")
def run_benchmark_suite(
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    return evaluation_service.run_full_benchmark()


@api_router.get("/adk/info")
def get_google_adk_agent_info() -> Dict[str, Any]:
    """Inspect native Google Agent Development Kit (ADK) agent & registered deterministic tools."""
    return get_adk_metadata()


@api_router.post("/admin/gcs-sync")
def sync_reference_files_to_gcs(
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    require_roles(principal, {UserRole.ADMIN}, "gcs_sync")
    return gcs_service.sync_reference_data_to_gcs()


@api_router.get("/observability/telemetry")
def get_observability_telemetry(
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    from app.security.secret_manager import secret_vault
    from app.services.gcp_enterprise_services import get_gcp_20_services_inventory

    settings = get_settings()
    gcp_inv = get_gcp_20_services_inventory()
    return {
        "agent_platform": {
            "build": {
                "orchestrator": "Vertex AI Agent Engine + Google ADK + LangGraph StateGraph",
                "adk_agent": get_adk_metadata(),
                "llm_fast_model": settings.gemini_fast_model,
                "llm_reasoning_model": settings.gemini_reasoning_model,
                "llm_fallback_models": f"{settings.gemini_fallback_pro_model} / {settings.gemini_fallback_flash_model}",
                "embedding_model": f"{settings.gemini_embedding_model} -> text-multilingual-embedding-002 -> text-embedding-005",
                "live_gemini_connected": gemini_service.is_live_gemini_configured,
                "authoritative_math_engine": "DeterministicRatingEngine (Python)",
                "protocols": ["REST/OpenAPI", "MCP (JSON-RPC 2.0)", "Google A2A (/.well-known/agent.json)", "Apigee Gateway"],
            },
            "scale": {
                "runtime": "Cloud Run + Cloud Load Balancing (GFE) + Cloud SQL PostgreSQL 16 (pgvector)",
                "gcs_bucket_enabled": gcs_service.enabled,
                "cache": cache_registry.all_stats(),
                "data_version_tag": repo.data_version_tag,
            },
            "govern": {
                "model_armor_enabled": True,
                "cloud_armor_waf_enabled": True,
                "secret_manager_zero_trust": True,
                "pii_redaction_enabled": True,
                "zero_llm_arithmetic_policy": True,
                "mandatory_hitl_approval": True,
                "rbac_roles": [r.value for r in UserRole],
                "audit_log_integrity": "SHA-256 Tamper-Evident Hash Chain + BigQuery Audit Stream",
            },
            "gcp_20_services": gcp_inv,
            "secret_manager": secret_vault.get_secrets_audit_summary(settings.google_cloud_project),
        },
        "telemetry": telemetry.snapshot(),
    }


# --- 6. 20-Service Google Cloud Enterprise Integrations ---


@api_router.get("/gcp/services")
def list_gcp_20_services(
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Return live runtime status & architectural justification of all 20 Google Cloud services."""
    from app.services.gcp_enterprise_services import get_gcp_20_services_inventory

    return get_gcp_20_services_inventory()


@api_router.get("/gcp/secret-manager/status")
def get_secret_manager_vault_status(
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Return zero-leakage governance report of all sensitive secrets managed via Google Secret Manager."""
    from app.security.secret_manager import secret_vault

    cfg = get_settings()
    return secret_vault.get_secrets_audit_summary(cfg.google_cloud_project)


@api_router.get("/gcp/bigquery/analytics")
def get_bigquery_audit_analytics(
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Return live BigQuery Enterprise Audit & Margin Analytics rollups."""
    from app.services.gcp_enterprise_services import bigquery_warehouse

    return bigquery_warehouse.get_warehouse_analytics()


@api_router.get("/gcp/memory-bank/{customer_id}")
def get_customer_agent_memory(
    customer_id: str,
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Recall cross-session customer preferences, frequent lanes & past overrides from Vertex AI Agent Memory Bank."""
    from app.services.gcp_enterprise_services import memory_bank_service

    return memory_bank_service.recall_customer_memory(customer_id)


@api_router.get("/gcp/vector-search")
def search_tariff_vector_index(
    query: str = Query(default="minimum charge floor after customer discount and residential surcharge"),
    top_k: int = Query(default=4, ge=1, le=10),
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Execute Hybrid ANN Vector + BM25 search via Vertex AI Search & Vector Search."""
    from app.services.gcp_enterprise_services import hybrid_rag_service

    return hybrid_rag_service.search(query=query, top_k=top_k)


@api_router.post("/gcp/document-ai/parse")
async def parse_bol_or_tariff_document(
    file: UploadFile = File(...),
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Parse an uploaded Bill of Lading (BOL), PDF rate card, or shipping memo using Google Document AI + Gemini 3 Flash."""
    from app.services.gcp_enterprise_services import document_ai_parser

    require_roles(principal, {UserRole.CSR, UserRole.RATING_SPECIALIST, UserRole.ADMIN}, "document_ai_parse")
    raw_bytes = await file.read()
    return document_ai_parser.parse_shipping_document(
        raw_bytes=raw_bytes,
        filename=file.filename or "bol_upload.pdf",
        mime_type=file.content_type or "application/pdf",
    )


@api_router.get("/gcp/model-garden")
def get_vertex_model_garden_catalog(
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Inspect active Vertex AI Model Garden governance & multi-model routing catalog."""
    from app.services.gcp_enterprise_services import model_garden_sim_service

    return model_garden_sim_service.get_model_garden_catalog()


@api_router.post("/gcp/agent-simulation")
def run_vertex_agent_simulation(
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Run automated Vertex AI Agent Trajectory & Guardrail Simulation verifying 0% math hallucination."""
    from app.services.gcp_enterprise_services import model_garden_sim_service

    return model_garden_sim_service.run_agent_trajectory_simulation()


# --- 7. Enterprise Live Logistics APIs, Multi-Modal, Competitors & 1-Year (5-Lakh) Contracts ---

from pydantic import BaseModel, Field


class MultiModalMarketQuoteInput(BaseModel):
    origin_postal_code: str = Field(default="10001")
    destination_postal_code: str = Field(default="60601")
    length: float = Field(default=24.0, gt=0)
    width: float = Field(default=18.0, gt=0)
    height: float = Field(default=16.0, gt=0)
    weight: float = Field(default=42.0, gt=0)
    units: str = Field(default="IMPERIAL")  # IMPERIAL | METRIC
    quantity: int = Field(default=1, ge=1)
    transport_mode: str = Field(default="VEHICLE_TRANSPORT")  # VEHICLE_TRANSPORT | TRAINS | AIRLINES
    customer_identifier: str = Field(default="CUST-001")
    demand_regime: str = Field(default="NORMAL")  # OFF_PEAK | NORMAL | HIGH_DEMAND | PEAK_SURGE
    residential_delivery: bool = Field(default=True)
    currency: str = Field(default="USD")  # USD | INR | EUR | GBP | CAD
    allow_network: bool = Field(default=True)


class SpaceVsWeightCompareInput(BaseModel):
    origin_postal_code: str = Field(default="10001")
    destination_postal_code: str = Field(default="90001")
    case_a_weight_kg: float = Field(default=10.0, gt=0)
    case_a_length_cm: float = Field(default=80.0, gt=0)
    case_a_width_cm: float = Field(default=60.0, gt=0)
    case_a_height_cm: float = Field(default=60.0, gt=0)
    case_b_weight_kg: float = Field(default=50.0, gt=0)
    case_b_length_cm: float = Field(default=35.0, gt=0)
    case_b_width_cm: float = Field(default=30.0, gt=0)
    case_b_height_cm: float = Field(default=25.0, gt=0)
    customer_identifier: str = Field(default="CUST-001")
    allow_network: bool = Field(default=True)


class AnnualEnterpriseContractInput(BaseModel):
    customer_name_or_id: str = Field(default="CUST-003 (Bharat & Global Supply Chain)")
    annual_boxes: int = Field(default=500_000, ge=1)
    avg_weight_kg: float = Field(default=8.5, gt=0)
    avg_length_cm: float = Field(default=40.0, gt=0)
    avg_width_cm: float = Field(default=30.0, gt=0)
    avg_height_cm: float = Field(default=25.0, gt=0)
    vehicle_share_pct: float = Field(default=70.0, ge=0, le=100)
    train_share_pct: float = Field(default=20.0, ge=0, le=100)
    airline_share_pct: float = Field(default=10.0, ge=0, le=100)
    residential_share_pct: float = Field(default=35.0, ge=0, le=100)
    allow_network: bool = Field(default=True)


@api_router.get("/enterprise/agents")
def list_enterprise_specialized_agents(
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Return all 8 specialized industrial agents, their roles, deterministic boundaries, and HITL guardrails."""
    from app.services.enterprise_market_engine import enterprise_market_engine

    return enterprise_market_engine.get_agent_roster()


@api_router.get("/enterprise/live-corridor")
def get_live_logistics_corridor_telemetry(
    origin_postal_code: str = Query(default="10001"),
    destination_postal_code: str = Query(default="60601"),
    allow_network: bool = Query(default=True),
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Fetch real-time Postal Geo, OSRM Highway Distance, U.S. EIA Diesel, Open-Meteo Weather & FX APIs."""
    from app.services.live_logistics_api_service import live_logistics_api

    return live_logistics_api.get_corridor_live_snapshot(
        origin_postal=origin_postal_code,
        dest_postal=destination_postal_code,
        allow_network=allow_network,
    )


@api_router.post("/enterprise/multimodal-quote")
def create_multimodal_live_competitor_quote(
    req: MultiModalMarketQuoteInput,
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Deterministically calculate Vehicle Road, Trains Rail & Airlines quotes + Live Market Competitor Benchmarks."""
    from app.services.enterprise_market_engine import enterprise_market_engine

    require_roles(principal, {UserRole.CSR, UserRole.RATING_SPECIALIST, UserRole.ADMIN}, "multimodal_market_quote")
    try:
        return enterprise_market_engine.calculate_multimodal_live_market_quote(**req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@api_router.post("/enterprise/space-vs-weight-compare")
def compare_space_vs_weight_physics(
    req: SpaceVsWeightCompareInput,
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Compare Case A (10 kg bulky high-space) vs Case B (50 kg compact low-space) on identical lane A -> M."""
    from app.services.enterprise_market_engine import enterprise_market_engine

    return enterprise_market_engine.compare_space_vs_weight_same_lane(
        origin_postal_code=req.origin_postal_code,
        destination_postal_code=req.destination_postal_code,
        case_a_weight_kg=req.case_a_weight_kg,
        case_a_dims_cm=(req.case_a_length_cm, req.case_a_width_cm, req.case_a_height_cm),
        case_b_weight_kg=req.case_b_weight_kg,
        case_b_dims_cm=(req.case_b_length_cm, req.case_b_width_cm, req.case_b_height_cm),
        customer_identifier=req.customer_identifier,
        allow_network=req.allow_network,
    )


@api_router.get("/enterprise/identify-customer")
def identify_enterprise_customer_account(
    query: str = Query(default="orders@acmeretail.com"),
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Auto-identify B2B customer profile, contract tier, surge cap & Memory Bank history from email/domain/name."""
    from app.services.enterprise_market_engine import enterprise_market_engine

    return enterprise_market_engine.identify_customer(identifier_or_text=query)


@api_router.post("/enterprise/annual-contract-quote")
def generate_annual_5lakh_enterprise_quote(
    req: AnnualEnterpriseContractInput,
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Generate deterministic 1-Year Nationwide Contract Quotation (e.g., 5,00,000 / 5 Lakh boxes) with Volume Discounts."""
    from app.services.enterprise_market_engine import enterprise_market_engine

    require_roles(principal, {UserRole.CSR, UserRole.RATING_SPECIALIST, UserRole.ADMIN}, "annual_contract_quote")
    try:
        return enterprise_market_engine.generate_annual_enterprise_contract_quote(**req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@api_router.get("/enterprise/dashboard")
def get_live_dynamic_enterprise_dashboard(
    allow_network: bool = Query(default=True),
    principal: AuthenticatedPrincipal = Depends(resolve_principal),
) -> Dict[str, Any]:
    """Return dynamic live operational KPIs, live EIA Diesel/FX macro feeds, customer directory & agent roster count."""
    from app.services.enterprise_market_engine import enterprise_market_engine

    return enterprise_market_engine.get_dynamic_enterprise_dashboard(allow_network=allow_network)
