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
    app_version: str = "2.0.0"
    environment: str = "development"  # development | staging | production
    host: str = "0.0.0.0"
    port: int = 8080

    # Data & Database (supports Cloud SQL PostgreSQL via DATABASE_URL or local SQLite)
    data_dir: Path = BASE_DIR / "data"
    database_url: str = f"sqlite:///{(BASE_DIR / 'shipment_rating.db').as_posix()}"

    # Latest Google Cloud & Vertex AI Gemini 3.1 / Gemini 3 + Gemini Embedding Models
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
    """Optional GCP Secret Manager helper used in Cloud Run production."""
    proj = project_id or os.getenv("GOOGLE_CLOUD_PROJECT")
    if not proj:
        return None
    try:
        from google.cloud import secretmanager  # type: ignore

        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{proj}/secrets/{secret_id}/versions/latest"
        response = client.access_secret_version(request={"name": name})
        return response.payload.data.decode("UTF-8").strip()
    except Exception:
        return None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    if not settings.gemini_api_key and settings.google_cloud_project:
        secret_val = load_gcp_secret("GEMINI_API_KEY", settings.google_cloud_project)
        if secret_val:
            settings.gemini_api_key = secret_val
    return settings
