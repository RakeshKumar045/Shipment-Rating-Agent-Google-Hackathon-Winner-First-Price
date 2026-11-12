"""Scale Pillar: Thread-safe Multi-Tier LRU + TTL Cache Manager.

Caches:
1. Zone prefix lookups
2. Customer active tariff lookups
3. Deterministic quote idempotency fingerprints (SHA-256 of normalized input + tariff version)
4. Semantic tariff clause embeddings
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from typing import Any, Dict, Optional


class TTLLRUCache:
    """Thread-safe bounded LRU cache with per-entry TTL expiration and telemetry."""

    def __init__(self, name: str, max_size: int = 512, ttl_seconds: int = 600) -> None:
        self.name = name
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._store: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._lock = threading.RLock()
        self.hits = 0
        self.misses = 0
        self.evictions = 0

    def get(self, key: str) -> Optional[Any]:
        now = time.monotonic()
        with self._lock:
            item = self._store.get(key)
            if item is None:
                self.misses += 1
                return None
            expires_at, value = item
            if now > expires_at:
                del self._store[key]
                self.misses += 1
                return None
            self._store.move_to_end(key)
            self.hits += 1
            return value

    def set(self, key: str, value: Any, ttl_override: Optional[int] = None) -> None:
        ttl = ttl_override if ttl_override is not None else self.ttl_seconds
        expires_at = time.monotonic() + ttl
        with self._lock:
            if key in self._store:
                self._store.move_to_end(key)
            self._store[key] = (expires_at, value)
            while len(self._store) > self.max_size:
                self._store.popitem(last=False)
                self.evictions += 1

    def invalidate_all(self) -> int:
        with self._lock:
            count = len(self._store)
            self._store.clear()
            return count

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            total = self.hits + self.misses
            return {
                "cache_name": self.name,
                "entries": len(self._store),
                "max_size": self.max_size,
                "ttl_seconds": self.ttl_seconds,
                "hits": self.hits,
                "misses": self.misses,
                "evictions": self.evictions,
                "hit_ratio": round(self.hits / total, 4) if total > 0 else 0.0,
            }


class RatingCacheRegistry:
    """Central cache registry invalidated automatically whenever real-time reference data changes."""

    def __init__(self, ttl_seconds: int = 600, max_entries: int = 1024) -> None:
        self.zone_cache = TTLLRUCache("zone_lookup", max_size=max_entries, ttl_seconds=ttl_seconds)
        self.tariff_cache = TTLLRUCache("tariff_lookup", max_size=max_entries, ttl_seconds=ttl_seconds)
        self.quote_fingerprint_cache = TTLLRUCache("quote_idempotency", max_size=max_entries, ttl_seconds=ttl_seconds)
        self.embedding_cache = TTLLRUCache("semantic_embeddings", max_size=max_entries, ttl_seconds=3600)
        self.nl_extraction_cache = TTLLRUCache("nl_extraction", max_size=512, ttl_seconds=ttl_seconds)

    @staticmethod
    def compute_fingerprint(payload: Dict[str, Any], data_version_tag: str) -> str:
        """Compute canonical SHA-256 fingerprint excluding transient IDs."""
        canonical = dict(payload)
        canonical.pop("shipment_id", None)
        canonical.pop("request_note", None)
        canonical["_data_version"] = data_version_tag
        raw = json.dumps(canonical, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def invalidate_pricing_caches(self) -> Dict[str, int]:
        """Flush pricing caches immediately upon real-time tariff/zone/fuel upload."""
        return {
            "zone_cleared": self.zone_cache.invalidate_all(),
            "tariff_cleared": self.tariff_cache.invalidate_all(),
            "quote_fingerprint_cleared": self.quote_fingerprint_cache.invalidate_all(),
        }

    def all_stats(self) -> Dict[str, Any]:
        caches = [
            self.zone_cache.stats(),
            self.tariff_cache.stats(),
            self.quote_fingerprint_cache.stats(),
            self.embedding_cache.stats(),
            self.nl_extraction_cache.stats(),
        ]
        total_hits = sum(c["hits"] for c in caches)
        total_misses = sum(c["misses"] for c in caches)
        denom = total_hits + total_misses
        return {
            "overall_hit_ratio": round(total_hits / denom, 4) if denom else 0.0,
            "total_hits": total_hits,
            "total_misses": total_misses,
            "tiers": caches,
        }


cache_registry = RatingCacheRegistry()
