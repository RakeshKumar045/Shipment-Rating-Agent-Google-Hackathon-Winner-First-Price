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
        "Authoritative pre-booking parcel & freight rating AI Worker. Combines Gemini 2.5 extraction "
        "and semantic policy grounding with a 100% deterministic Python pricing engine and mandatory Human-in-the-Loop approval."
    ),
    "url": "/a2a",
    "version": "1.0.0",
    "provider": {"organization": "Team TTLH — Consumer InnovateAI Hackathon", "platform": "Google Cloud Run + Vertex AI"},
    "capabilities": {
        "streaming": False,
        "pushNotifications": False,
        "stateTransitionHistory": True,
        "humanInTheLoop": True,
    },
    "authentication": {"schemes": ["Bearer", "GCP-IAP"]},
    "defaultInputModes": ["application/json", "text/plain"],
    "defaultOutputModes": ["application/json"],
    "skills": [
        {
            "id": "rate-structured-shipment",
            "name": "Deterministic Shipment Quote Calculation",
            "description": "Validates shipment, derives zone & billable weight, applies versioned customer tariff, fuel, and accessorials.",
            "tags": ["logistics", "pricing", "tariff", "parcel"],
        },
        {
            "id": "rate-natural-language-request",
            "name": "Natural Language Shipment Extraction & Rating",
            "description": "Extracts shipment parameters from CSR emails/chats via Gemini 2.5 without guessing missing dimensions.",
            "tags": ["nlp", "extraction", "gemini"],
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
