"""Model Context Protocol (MCP) Server Adapter.

Exposes deterministic Shipment Rating Agent tools over standard MCP JSON-RPC 2.0 and REST
so external AI agents (Gemini CLI, Antigravity, Vertex Agent Studio, Claude) can discover
and invoke authoritative rating tools without performing LLM math.
"""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.agent.workflow import orchestrator
from app.models.schemas import ShipmentRequestInput
from app.observability.telemetry import telemetry
from app.services.data_repository import repo

mcp_router = APIRouter(prefix="/mcp", tags=["MCP (Model Context Protocol)"])

MCP_TOOLS_CATALOG: List[Dict[str, Any]] = [
    {
        "name": "lookup_shipping_zone",
        "description": "Deterministically resolve origin and destination postal codes to an authoritative rating zone and rule ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "origin_postal_code": {"type": "string", "description": "Origin 5-digit US postal code"},
                "destination_postal_code": {"type": "string", "description": "Destination 5-digit US postal code"},
            },
            "required": ["origin_postal_code", "destination_postal_code"],
        },
    },
    {
        "name": "retrieve_customer_tariff",
        "description": "Retrieve active versioned customer tariff, dimensional divisor, discount, minimum charge, and weight breaks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "string", "default": "CUST-001"},
                "service_level": {"type": "string", "default": "STANDARD"},
            },
            "required": ["customer_id"],
        },
    },
    {
        "name": "calculate_shipment_quote",
        "description": "Execute end-to-end deterministic shipment rating and return itemized quote, rule evidence, and HITL status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "string", "default": "CUST-001"},
                "origin_postal_code": {"type": "string"},
                "destination_postal_code": {"type": "string"},
                "service_level": {"type": "string", "default": "STANDARD"},
                "residential_delivery": {"type": "boolean", "default": False},
                "packages": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "length_in": {"type": "number"},
                            "width_in": {"type": "number"},
                            "height_in": {"type": "number"},
                            "actual_weight_lb": {"type": "number"},
                        },
                    },
                },
            },
            "required": ["origin_postal_code", "destination_postal_code", "packages"],
        },
    },
    {
        "name": "get_quote_decision_audit",
        "description": "Fetch tamper-evident SHA-256 hash-chained decision log entries for a quote.",
        "inputSchema": {
            "type": "object",
            "properties": {"quote_id": {"type": "string"}},
            "required": ["quote_id"],
        },
    },
    {
        "name": "calculate_multimodal_competitor_quote",
        "description": "Calculate live API-grounded deterministic rates across Vehicle Road, Rail Trains & Airlines with UPS/FedEx/DHL competitor benchmarks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "origin_postal_code": {"type": "string", "default": "10001"},
                "destination_postal_code": {"type": "string", "default": "60601"},
                "length": {"type": "number", "default": 24},
                "width": {"type": "number", "default": 18},
                "height": {"type": "number", "default": 16},
                "weight": {"type": "number", "default": 42},
                "units": {"type": "string", "default": "IMPERIAL"},
                "transport_mode": {"type": "string", "default": "VEHICLE_TRANSPORT"},
                "customer_identifier": {"type": "string", "default": "CUST-001"},
            },
            "required": ["origin_postal_code", "destination_postal_code"],
        },
    },
    {
        "name": "calculate_annual_enterprise_contract",
        "description": "Generate a deterministic 1-year high-volume nationwide contract quote (e.g., 500,000 / 5 Lakh boxes) with volume tier discounts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "customer_name_or_id": {"type": "string", "default": "CUST-003"},
                "annual_boxes": {"type": "integer", "default": 500000},
                "avg_weight_kg": {"type": "number", "default": 8.5},
            },
            "required": ["annual_boxes"],
        },
    },
]


class MCPCallRequest(BaseModel):
    name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)


class MCPJsonRpcRequest(BaseModel):
    jsonrpc: str = "2.0"
    id: Any = 1
    method: str
    params: Dict[str, Any] = Field(default_factory=dict)


def _execute_mcp_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    telemetry.increment("mcp_tool_call_count")
    if name == "lookup_shipping_zone":
        o_pref = str(args.get("origin_postal_code", ""))[:3]
        d_pref = str(args.get("destination_postal_code", ""))[:3]
        res = repo.lookup_zone(o_pref, d_pref)
        if not res:
            return {"mapped": False, "origin_prefix": o_pref, "destination_prefix": d_pref}
        return {"mapped": True, "zone": res[0], "rule_id": res[1], "origin_prefix": o_pref, "destination_prefix": d_pref}

    if name == "retrieve_customer_tariff":
        tariffs = repo.get_customer_tariffs(
            args.get("customer_id", "CUST-001"),
            args.get("service_level"),
        )
        return {"count": len(tariffs), "tariffs": tariffs, "fuel_index": repo.get_active_fuel_index()}

    if name == "calculate_shipment_quote":
        req = ShipmentRequestInput.model_validate(args)
        quote = orchestrator.execute_structured_rating(req, actor="mcp.client@agent-mesh", actor_role="CSR")
        return quote.model_dump(mode="json")

    if name == "get_quote_decision_audit":
        logs = repo.list_decision_logs(quote_id=args.get("quote_id"))
        return {"quote_id": args.get("quote_id"), "decision_logs": logs}

    if name == "calculate_multimodal_competitor_quote":
        from app.services.enterprise_market_engine import enterprise_market_engine

        return enterprise_market_engine.calculate_multimodal_live_market_quote(
            origin_postal_code=str(args.get("origin_postal_code", "10001")),
            destination_postal_code=str(args.get("destination_postal_code", "60601")),
            length=float(args.get("length", 24.0)),
            width=float(args.get("width", 18.0)),
            height=float(args.get("height", 16.0)),
            weight=float(args.get("weight", 42.0)),
            units=str(args.get("units", "IMPERIAL")),
            transport_mode=str(args.get("transport_mode", "VEHICLE_TRANSPORT")),
            customer_identifier=str(args.get("customer_identifier", "CUST-001")),
        )

    if name == "calculate_annual_enterprise_contract":
        from app.services.enterprise_market_engine import enterprise_market_engine

        return enterprise_market_engine.generate_annual_enterprise_contract_quote(
            customer_name_or_id=str(args.get("customer_name_or_id", "CUST-003")),
            annual_boxes=int(args.get("annual_boxes", 500000)),
            avg_weight_kg=float(args.get("avg_weight_kg", 8.5)),
        )

    raise HTTPException(status_code=404, detail=f"Unknown MCP tool '{name}'.")


@mcp_router.get("/tools")
def list_mcp_tools() -> Dict[str, Any]:
    return {"protocol": "MCP/2025-06", "server": "shipment-rating-agent-mcp", "tools": MCP_TOOLS_CATALOG}


@mcp_router.post("/call")
def call_mcp_tool(payload: MCPCallRequest) -> Dict[str, Any]:
    result = _execute_mcp_tool(payload.name, payload.arguments)
    return {"tool": payload.name, "isError": False, "content": [{"type": "json", "data": result}]}


@mcp_router.post("/rpc")
def mcp_json_rpc(rpc: MCPJsonRpcRequest) -> Dict[str, Any]:
    """Standard JSON-RPC 2.0 endpoint supporting tools/list and tools/call."""
    if rpc.method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": rpc.id,
            "result": {
                "protocolVersion": "2025-06-18",
                "serverInfo": {"name": "shipment-rating-agent", "version": "1.0.0"},
                "capabilities": {"tools": {"listChanged": True}},
            },
        }
    if rpc.method == "tools/list":
        return {"jsonrpc": "2.0", "id": rpc.id, "result": {"tools": MCP_TOOLS_CATALOG}}
    if rpc.method == "tools/call":
        tool_name = rpc.params.get("name", "")
        tool_args = rpc.params.get("arguments", {})
        data = _execute_mcp_tool(tool_name, tool_args)
        return {"jsonrpc": "2.0", "id": rpc.id, "result": {"content": [{"type": "text", "text": str(data)}], "structuredContent": data}}

    return {"jsonrpc": "2.0", "id": rpc.id, "error": {"code": -32601, "message": f"Method '{rpc.method}' not found"}}
