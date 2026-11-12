"""Google Cloud Storage (GCS) Adapter for Tariffs, Zones, Fuel & Quote Audit Snapshots."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from app.config import get_settings


class CloudStorageService:
    """Syncs tariff reference files and quote audit snapshots with `gs://<GCS_BUCKET_NAME>` when configured."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def enabled(self) -> bool:
        return bool(self.settings.gcs_bucket_name)

    def upload_json_snapshot(self, object_path: str, payload: Dict[str, Any]) -> Optional[str]:
        if not self.enabled:
            return None
        try:
            from google.cloud import storage  # type: ignore

            client = storage.Client(project=self.settings.google_cloud_project)
            bucket = client.bucket(self.settings.gcs_bucket_name)
            blob = bucket.blob(object_path)
            blob.upload_from_string(json.dumps(payload, indent=2, default=str), content_type="application/json")
            return f"gs://{self.settings.gcs_bucket_name}/{object_path}"
        except Exception:
            return None

    def sync_reference_data_to_gcs(self, data_dir: Optional[Path] = None) -> Dict[str, Any]:
        if not self.enabled:
            return {"synced": False, "reason": "GCS_BUCKET_NAME not configured"}
        src_dir = data_dir or self.settings.data_dir
        uploaded = []
        try:
            from google.cloud import storage  # type: ignore

            client = storage.Client(project=self.settings.google_cloud_project)
            bucket = client.bucket(self.settings.gcs_bucket_name)
            mapping = {
                "tariffs.json": "tariffs/tariffs.json",
                "accessorial_rules.json": "tariffs/accessorial_rules.json",
                "zone_table.csv": "zones/zone_table.csv",
                "fuel_index.json": "fuel/fuel_index.json",
                "shipments.json": "test-data/shipments.json",
            }
            for local_name, gcs_key in mapping.items():
                fpath = src_dir / local_name
                if fpath.exists():
                    blob = bucket.blob(gcs_key)
                    blob.upload_from_filename(str(fpath))
                    uploaded.append(f"gs://{self.settings.gcs_bucket_name}/{gcs_key}")
            return {"synced": True, "uploaded_objects": uploaded}
        except Exception as exc:
            return {"synced": False, "error": str(exc)}


gcs_service = CloudStorageService()
