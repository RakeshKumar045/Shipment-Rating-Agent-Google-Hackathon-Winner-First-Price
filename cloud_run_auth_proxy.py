"""Lightweight Google IAM Authenticated Proxy to your LIVE Cloud Run Service.

Exactly mirrors 'gcloud run services proxy' without requiring Administrator
rights to install the 'cloud-run-proxy' binary into Program Files.
"""

from __future__ import annotations

import subprocess
import time
from typing import Optional

import httpx
import uvicorn
from fastapi import FastAPI, Request, Response

CLOUD_RUN_URL = "https://shipment-rating-agent-828994036889.us-central1.run.app"
LOCAL_PORT = 8088

proxy_app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
_cached_token: Optional[str] = None
_token_expiry: float = 0.0


def _get_gcloud_identity_token() -> str:
    global _cached_token, _token_expiry
    now = time.time()
    if _cached_token and now < _token_expiry:
        return _cached_token
    cmd = ["gcloud.cmd", "auth", "print-identity-token"]
    token = subprocess.check_output(cmd, text=True).strip()
    _cached_token = token
    _token_expiry = now + 2400  # Refresh every 40 minutes (tokens last 60m)
    return token


@proxy_app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
async def forward_to_cloud_run(full_path: str, request: Request) -> Response:
    token = _get_gcloud_identity_token()
    target_url = f"{CLOUD_RUN_URL}/{full_path}"
    if request.url.query:
        target_url = f"{target_url}?{request.url.query}"

    fwd_headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in {"host", "content-length", "connection", "authorization"}
    }
    fwd_headers["Authorization"] = f"Bearer {token}"

    body = await request.body()
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.request(
            method=request.method,
            url=target_url,
            headers=fwd_headers,
            content=body,
        )

    excluded = {"content-encoding", "transfer-encoding", "connection", "content-length"}
    resp_headers = {k: v for k, v in resp.headers.items() if k.lower() not in excluded}
    return Response(content=resp.content, status_code=resp.status_code, headers=resp_headers)


if __name__ == "__main__":
    print(f"=== Connected to LIVE Google Cloud Run: {CLOUD_RUN_URL} ===")
    print(f"=== Open in Browser: http://127.0.0.1:{LOCAL_PORT}/ ===")
    uvicorn.run(proxy_app, host="127.0.0.1", port=LOCAL_PORT, log_level="info")
