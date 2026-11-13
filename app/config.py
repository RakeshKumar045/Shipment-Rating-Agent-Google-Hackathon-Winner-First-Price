"""Configuration and GCP Secret Manager / Environment loader."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application configuration supporting local dev and GCP Cloud Run with latest Gemini 3.x models."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Shipment Rating Agent"
    app_version: str = "2.1.0"
    environment: str = "development"  # development | staging | production
    host: str = "0.0.0.0"
    port: int = 8080

    # Data & Database (supports Cloud SQL PostgreSQL 16 + pgvector via Secret Manager or local SQLite)
    data_dir: Path = BASE_DIR / "data"
    database_url: str = f"sqlite:///{(BASE_DIR / 'shipment_rating.db').as_posix()}"

    # Latest Google Cloud & Vertex AI Gemini 3.1 / Gemini 3 + Gemini Embedding + 20-Service Ecosystem
    google_cloud_project: Optional[str] = None
    google_cloud_location: str = "us-central1"
    google_cloud_global_location: str = "global"
    use_vertex_ai: bool = False
    gemini_api_key: Optional[str] = None
    gemini_fast_model: str = "gemini-3-flash-preview"
    gemini_reasoning_model: str = "gemini-3.1-pro-preview"
    gemini_fallback_pro_model: str = "gemini-2.5-pro"
    gemini_fallback_flash_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    gcs_bucket_name: Optional[str] = None
    bigquery_dataset_id: str = "shipment_rating_analytics"
    document_ai_processor_id: Optional[str] = None
    vertex_search_datastore_id: Optional[str] = None
    identity_platform_audience: Optional[str] = None
    apigee_gateway_api_key: Optional[str] = None
    langsmith_tracing_enabled: bool = False

    # Scale & Caching
    cache_ttl_seconds: int = 600
    cache_max_entries: int = 1024
    rate_limit_per_minute: int = 180

    # Governance & Thresholds
    anomaly_total_charge_threshold: float = 500.0
    max_single_package_weight_lb: float = 150.0
    max_single_package_length_in: float = 108.0
    supported_commodities: tuple[str, ...] = ("GENERAL", "RETAIL", "ELECTRONICS", "APPAREL")


def load_gcp_secret(secret_id: str, project_id: Optional[str] = None) -> Optional[str]:
    """Delegate secret resolution to the centralized Zero-Trust SecretManagerVault."""
    from app.security.secret_manager import secret_vault

    return secret_vault.get_secret(secret_id, project_id=project_id)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    from app.security.secret_manager import secret_vault

    settings = Settings()
    proj = settings.google_cloud_project

    if proj:
        # Resolve all sensitive credentials from Google Cloud Secret Manager when not explicitly overridden
        default_sqlite = f"sqlite:///{(BASE_DIR / 'shipment_rating.db').as_posix()}"
        if settings.database_url == default_sqlite:
            sm_db = secret_vault.get_secret("SHIPMENT_DATABASE_URL", project_id=proj)
            if sm_db:
                settings.database_url = sm_db

        if not settings.gemini_api_key:
            sm_gem = secret_vault.get_secret("GEMINI_API_KEY", project_id=proj)
            if sm_gem:
                settings.gemini_api_key = sm_gem

        if not settings.apigee_gateway_api_key:
            settings.apigee_gateway_api_key = secret_vault.get_secret("APIGEE_GATEWAY_API_KEY", project_id=proj)

        if not settings.identity_platform_audience:
            settings.identity_platform_audience = secret_vault.get_secret(
                "IDENTITY_PLATFORM_AUDIENCE", project_id=proj
            )

        if not settings.document_ai_processor_id:
            settings.document_ai_processor_id = secret_vault.get_secret(
                "DOCUMENT_AI_PROCESSOR_ID", project_id=proj
            )

        sm_bq = secret_vault.get_secret("BIGQUERY_DATASET_ID", project_id=proj, fallback_default=settings.bigquery_dataset_id)
        if sm_bq:
            settings.bigquery_dataset_id = sm_bq

        if secret_vault.get_secret("LANGSMITH_API_KEY", project_id=proj):
            settings.langsmith_tracing_enabled = True

    return settings
