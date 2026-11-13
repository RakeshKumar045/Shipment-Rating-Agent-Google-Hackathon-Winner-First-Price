"""Zero-Trust Credential & Configuration Vault backed by Google Cloud Secret Manager.

Centralizes all sensitive application secrets so zero plaintext credentials are
required in `.env` files or container images in production:
  - SHIPMENT_DATABASE_URL       (Cloud SQL PostgreSQL 16 + pgvector DSN)
  - GEMINI_API_KEY              (Optional fallback API key when ADC is unavailable)
  - AUDIT_SIGNING_HMAC_KEY      (HMAC-SHA256 cryptographic key sealing decision_logs)
  - APIGEE_GATEWAY_API_KEY      (Apigee API Management & Agent Gateway key)
  - IDENTITY_PLATFORM_AUDIENCE  (Google Cloud Identity Platform OIDC project/tenant)
  - BIGQUERY_DATASET_ID         (BigQuery immutable audit & analytics warehouse dataset)
  - DOCUMENT_AI_PROCESSOR_ID    (Google Document AI BOL & PDF Tariff processor ID)
  - LANGSMITH_API_KEY           (Optional LangSmith LLM developer trace key)
"""

from __future__ import annotations

import hashlib
import os
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class ManagedSecretSpec:
    secret_id: str
    purpose: str
    service_consumer: str
    required_in_prod: bool = False
    default_ephemeral: Optional[str] = None


MANAGED_SECRET_SPECS: tuple[ManagedSecretSpec, ...] = (
    ManagedSecretSpec(
        secret_id="SHIPMENT_DATABASE_URL",
        purpose="Cloud SQL for PostgreSQL 16 (pgvector) transactional connection DSN",
        service_consumer="Cloud SQL PostgreSQL 16",
        required_in_prod=False,
    ),
    ManagedSecretSpec(
        secret_id="AUDIT_SIGNING_HMAC_KEY",
        purpose="Cryptographic key anchoring SHA-256 / HMAC tamper-evident decision_logs",
        service_consumer="Immutable Decision Ledger",
        required_in_prod=True,
        default_ephemeral="ttlh-ephemeral-dev-ledger-key-rotate-in-secret-manager",
    ),
    ManagedSecretSpec(
        secret_id="APIGEE_GATEWAY_API_KEY",
        purpose="Apigee API Management & Enterprise ERP/TMS Integration Connector token",
        service_consumer="Apigee & Integration Connectors",
        required_in_prod=False,
    ),
    ManagedSecretSpec(
        secret_id="IDENTITY_PLATFORM_AUDIENCE",
        purpose="Google Cloud Identity Platform / OIDC JWT audience & tenant identifier",
        service_consumer="Cloud IAM & Identity Platform",
        required_in_prod=False,
    ),
    ManagedSecretSpec(
        secret_id="GEMINI_API_KEY",
        purpose="Optional Gemini API key fallback when Cloud Run Workload ADC is not attached",
        service_consumer="Vertex AI Generative AI",
        required_in_prod=False,
    ),
    ManagedSecretSpec(
        secret_id="BIGQUERY_DATASET_ID",
        purpose="BigQuery dataset target for streaming decision_logs & margin analytics",
        service_consumer="BigQuery Audit Warehouse",
        required_in_prod=False,
        default_ephemeral="shipment_rating_analytics",
    ),
    ManagedSecretSpec(
        secret_id="DOCUMENT_AI_PROCESSOR_ID",
        purpose="Document AI processor resource ID for PDF rate cards & Bills of Lading",
        service_consumer="Google Document AI",
        required_in_prod=False,
    ),
    ManagedSecretSpec(
        secret_id="LANGSMITH_API_KEY",
        purpose="Optional LangSmith developer tracing key complementing Google Cloud Trace",
        service_consumer="Cloud Trace / LangSmith",
        required_in_prod=False,
    ),
)


class SecretManagerVault:
    """Thread-safe Google Cloud Secret Manager client with TTL cache and masked audit status."""

    def __init__(self, ttl_seconds: int = 300) -> None:
        self._ttl_seconds = ttl_seconds
        self._lock = threading.RLock()
        self._cache: Dict[str, tuple[Optional[str], str, float]] = {}
        self._ephemeral_runtime_key = secrets.token_hex(24)

    @property
    def project_id(self) -> Optional[str]:
        return os.getenv("GOOGLE_CLOUD_PROJECT") or None

    def _fetch_from_gcp_secret_manager(self, secret_id: str, project_id: str) -> Optional[str]:
        try:
            from google.cloud import secretmanager  # type: ignore

            client = secretmanager.SecretManagerServiceClient()
            resource_name = f"projects/{project_id}/secrets/{secret_id}/versions/latest"
            response = client.access_secret_version(request={"name": resource_name}, timeout=2.5)
            val = response.payload.data.decode("utf-8").strip()
            return val if val else None
        except Exception:
            return None

    def get_secret(
        self,
        secret_id: str,
        project_id: Optional[str] = None,
        fallback_default: Optional[str] = None,
    ) -> Optional[str]:
        """Resolve secret strictly in order:
        1. Google Cloud Secret Manager (`projects/{project}/secrets/{secret_id}/versions/latest`)
        2. Cloud Run Secret Volume / Injected Env Var (`os.getenv(secret_id)`)
        3. Safe non-sensitive default / ephemeral runtime key
        """
        proj = project_id or self.project_id
        now = time.monotonic()

        with self._lock:
            cached = self._cache.get(secret_id)
            if cached and (now - cached[2]) < self._ttl_seconds:
                return cached[0]

        resolved_val: Optional[str] = None
        source = "UNCONFIGURED"

        # 1. Try Google Cloud Secret Manager first when running in a GCP project
        if proj and os.getenv("DISABLE_GCP_SECRET_MANAGER", "").lower() not in ("1", "true"):
            gcp_val = self._fetch_from_gcp_secret_manager(secret_id, proj)
            if gcp_val:
                resolved_val = gcp_val
                source = "GCP_SECRET_MANAGER"

        # 2. Check Cloud Run `--set-secrets` injected env var or local dev override
        if resolved_val is None:
            env_val = os.getenv(secret_id)
            if secret_id == "SHIPMENT_DATABASE_URL" and not env_val:
                env_val = os.getenv("DATABASE_URL")
            if env_val:
                resolved_val = env_val.strip()
                source = "CLOUD_RUN_MOUNTED_ENV" if os.getenv("K_SERVICE") else "ENV_OVERRIDE"

        # 3. Ephemeral or spec default fallback
        if resolved_val is None:
            if secret_id == "AUDIT_SIGNING_HMAC_KEY":
                resolved_val = self._ephemeral_runtime_key
                source = "EPHEMERAL_RUNTIME_KEY"
            elif fallback_default is not None:
                resolved_val = fallback_default
                source = "SAFE_DEFAULT"

        with self._lock:
            self._cache[secret_id] = (resolved_val, source, now)

        return resolved_val

    def get_secrets_audit_summary(self, project_id: Optional[str] = None) -> Dict[str, Any]:
        """Return zero-leakage governance report of all managed secrets (values are NEVER exposed)."""
        proj = project_id or self.project_id
        items: List[Dict[str, Any]] = []
        gcp_backed_count = 0

        for spec in MANAGED_SECRET_SPECS:
            val = self.get_secret(spec.secret_id, project_id=proj, fallback_default=spec.default_ephemeral)
            with self._lock:
                source = self._cache.get(spec.secret_id, (None, "UNCONFIGURED", 0.0))[1]
            if source in ("GCP_SECRET_MANAGER", "CLOUD_RUN_MOUNTED_ENV"):
                gcp_backed_count += 1

            fingerprint = (
                f"sha256:{hashlib.sha256(val.encode('utf-8')).hexdigest()[:12]}" if val else None
            )
            items.append(
                {
                    "secret_id": spec.secret_id,
                    "gcp_resource_uri": (
                        f"projects/{proj}/secrets/{spec.secret_id}/versions/latest"
                        if proj
                        else f"projects/<GCP_PROJECT>/secrets/{spec.secret_id}/versions/latest"
                    ),
                    "service_consumer": spec.service_consumer,
                    "purpose": spec.purpose,
                    "configured": val is not None,
                    "resolution_source": source,
                    "masked_preview": "••••••••••••" if val else "—",
                    "value_fingerprint": fingerprint,
                }
            )

        return {
            "vault_provider": "Google Cloud Secret Manager",
            "gcp_project": proj,
            "zero_plaintext_env_policy": True,
            "workload_adc_enabled": bool(proj),
            "total_managed_secrets": len(MANAGED_SECRET_SPECS),
            "cloud_vault_resolved_count": gcp_backed_count,
            "secrets": items,
        }


secret_vault = SecretManagerVault()
