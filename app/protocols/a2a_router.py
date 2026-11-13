"""Google Agent2Agent (A2A) Protocol Discovery & Task Delegation Endpoints.

Implements:
- `GET /.well-known/agent.json`: Standard A2A Agent Card advertising capabilities, skills, and auth
- `POST /a2a/tasks/send`: Accepts structured or natural-language rating tasks from peer agents
- `GET /a2a/tasks/{task_id}`: Returns live task/quote state (supporting async HITL approval polling)
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.agent.workflow import orchestrator
from app.models.schemas import NaturalLanguageRatingRequest, ShipmentRequestInput
from app.observability.telemetry import telemetry
from app.services.data_repository import repo

a2a_router = APIRouter(tags=["A2A (Agent-to-Agent Protocol)"])

AGENT_CARD: Dict[str, Any] = {
    "name": "Shipment Rating Agent (Team TTLH)",
    "description": (
        "Authoritative pre-booking parcel & freight rating AI Worker on Vertex AI Agent Engine & Cloud Run. "
        "Combines Gemini 3.1 Pro / 3 Flash extraction & Hybrid Vector Search with a 100% deterministic Python pricing engine and mandatory HITL."
    ),
    "url": "/a2a",
    "version": "2.1.0",
    "provider": {
        "organization": "Team TTLH — Consumer InnovateAI Hackathon",
        "platform": "Google Cloud Run + Vertex AI Agent Engine + Gemini 3.1",
    },
    "capabilities": {
        "streaming": False,
        "pushNotifications": False,
        "stateTransitionHistory": True,
        "humanInTheLoop": True,
        "agentRegistryPublished": True,
    },
    "authentication": {"schemes": ["Bearer", "GCP-IAP", "GCP-Identity-Platform", "Apigee-Key"]},
    "defaultInputModes": ["application/json", "text/plain", "application/pdf"],
    "defaultOutputModes": ["application/json"],
    "skills": [
        {
            "id": "rate-structured-shipment",
            "name": "Deterministic Shipment Rating Calculation",
            "description": "Validates shipment, derives zone & billable weight, applies versioned customer tariff, fuel, and accessorials.",
            "tags": ["logistics", "rating", "pricing", "tariff", "parcel"],
        },
        {
            "id": "rate-natural-language-request",
            "name": "Natural Language & Document AI Shipment Rating",
            "description": "Extracts shipment parameters from CSR emails/BOLs via Gemini 3 Flash + Document AI without guessing missing dimensions.",
            "tags": ["nlp", "document-ai", "extraction", "gemini-3"],
        },
    ],
}


class A2APart(BaseModel):
    type: str = "text"  # text | data
    text: Optional[str] = None
    data: Optional[Dict[str, Any]] = None


class A2AMessage(BaseModel):
    role: str = "user"
    parts: List[A2APart] = Field(default_factory=list)


class A2ATaskSendRequest(BaseModel):
    id: Optional[str] = None
    sessionId: Optional[str] = None
    callerAgent: str = "peer-order-management-agent"
    message: A2AMessage


@a2a_router.get("/.well-known/agent.json")
def get_agent_card() -> Dict[str, Any]:
    return AGENT_CARD


@a2a_router.get("/a2a/registry")
def get_agent_registry() -> Dict[str, Any]:
    """Enterprise Agent Registry listing this Shipment Rating Agent and interoperable Supply Chain peer agents."""
    return {
        "registry_provider": "Google Cloud Agent2Agent (A2A) Enterprise Registry",
        "primary_agent": AGENT_CARD,
        "connected_peer_agents": [
            {
                "agent_id": "order-intake-orchestrator-agent",
                "role": "Upstream Customer Order & OMS Agent",
                "protocol": "A2A JSON-RPC / REST",
                "delegation_target": "/a2a/tasks/send",
            },
            {
                "agent_id": "sap-tm-carrier-dispatch-connector",
                "role": "Downstream ERP / Carrier Booking Connector via Apigee",
                "protocol": "Apigee Integration Connector",
                "requires_hitl_approval": True,
            },
        ],
    }


@a2a_router.post("/a2a/tasks/send")
def send_a2a_task(task_req: A2ATaskSendRequest) -> Dict[str, Any]:
    telemetry.increment("a2a_task_count")
    data_part = next((p.data for p in task_req.message.parts if p.type == "data" and p.data), None)
    text_part = next((p.text for p in task_req.message.parts if p.type == "text" and p.text), None)

    if data_part:
        ship_input = ShipmentRequestInput.model_validate(data_part)
        quote = orchestrator.execute_structured_rating(ship_input, actor=task_req.callerAgent, actor_role="CSR")
    elif text_part:
        nl_input = NaturalLanguageRatingRequest(request_id=task_req.id, text=text_part)
        quote = orchestrator.execute_natural_language_rating(nl_input, actor=task_req.callerAgent, actor_role="CSR")
    else:
        raise HTTPException(status_code=422, detail="A2A message must contain either a 'data' part or a 'text' part.")

    a2a_state = "input-required" if quote.status.value in {"MISSING_DATA", "HUMAN_REVIEW_REQUIRED", "PENDING_APPROVAL"} else "completed"
    return {
        "id": quote.quote_id,
        "sessionId": task_req.sessionId or f"ses-{uuid.uuid4().hex[:8]}",
        "status": {
            "state": a2a_state,
            "quote_status": quote.status.value,
            "message": quote.explanation,
            "timestamp": quote.updated_at,
        },
        "artifacts": [
            {
                "name": "shipment_quote",
                "mimeType": "application/json",
                "parts": [{"type": "data", "data": quote.model_dump(mode="json")}],
            }
        ],
    }


@a2a_router.get("/a2a/tasks/{quote_id}")
def get_a2a_task_status(quote_id: str) -> Dict[str, Any]:
    stored = repo.get_quote(quote_id)
    if not stored:
        raise HTTPException(status_code=404, detail=f"A2A Task / Quote '{quote_id}' not found.")
    quote, _ = stored
    completed_states = {"APPROVED", "OVERRIDDEN", "BOOKED", "REJECTED"}
    return {
        "id": quote.quote_id,
        "status": {
            "state": "completed" if quote.status.value in completed_states else "input-required",
            "quote_status": quote.status.value,
            "approved_by": quote.approved_by,
            "booking_reference": quote.booking_reference,
            "updated_at": quote.updated_at,
        },
        "quote": quote.model_dump(mode="json"),
    }
