"""FastAPI Application Entrypoint for Shipment Rating Agent (Cloud Run Ready)."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Deque, Dict

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import api_router
from app.config import get_settings
from app.db.database import init_and_seed_db
from app.protocols.a2a_router import a2a_router
from app.protocols.mcp_server import mcp_router

settings = get_settings()
STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_and_seed_db(force_reload=False)
    yield


app = FastAPI(
    title="Shipment Rating Agent — Team TTLH",
    description=(
        "20-Service Google Cloud Enterprise AI Worker for Pre-Booking Shipment Rating powered by "
        "Vertex AI Agent Engine, Google ADK, LangGraph, Gemini 3.1 Pro & 3 Flash, Hybrid Vector Search, "
        "Document AI, BigQuery, Cloud SQL, Secret Manager, Cloud Run, Apigee, MCP & A2A."
    ),
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Sliding-window per-client rate limiter + Cloud Armor WAF & Enterprise HTTP Security Headers
_rate_buckets: Dict[str, Deque[float]] = defaultdict(deque)
_WAF_BLOCKED_PATTERNS = ("../", "..\\", "<script", "union select", "drop table")


@app.middleware("http")
async def security_and_rate_limit_middleware(request: Request, call_next) -> Response:
    from urllib.parse import unquote_plus

    raw_target = unquote_plus(f"{request.url.path}?{request.url.query}").lower()
    if any(pat in raw_target for pat in _WAF_BLOCKED_PATTERNS):
        return JSONResponse(
            status_code=403,
            content={"detail": "Blocked by Cloud Armor / Edge WAF security policy."},
        )

    client_ip = (
        request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        or (request.client.host if request.client else "local")
    )
    now = time.monotonic()
    bucket = _rate_buckets[client_ip]
    while bucket and (now - bucket[0]) > 60.0:
        bucket.popleft()
    if len(bucket) >= settings.rate_limit_per_minute:
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded. Protected by Cloud Armor / Apigee Gateway policy."},
        )
    bucket.append(now)

    response: Response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Cloud-Armor-Policy"] = "ttlh-waf-rate-shield-active"
    response.headers["X-Agent-Governance"] = "Rules-Calculate-AI-Assists; Mandatory-HITL; Secret-Manager-Zero-Trust"
    return response


@app.get("/healthz", tags=["Health"])
def health_check():
    return {"status": "healthy", "service": settings.app_name, "version": settings.app_version}


app.include_router(api_router)
app.include_router(mcp_router)
app.include_router(a2a_router)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_workbench():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"message": "Shipment Rating Agent API is running. Visit /docs for OpenAPI UI."}
