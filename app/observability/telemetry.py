"""Optimize Pillar: OpenTelemetry Tracing, Cloud Logging Structured Logs & Cloud Monitoring KPIs."""

from __future__ import annotations

import json
import logging
import statistics
import threading
import time
import uuid
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Deque, Dict, Iterator, List, Optional

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider

resource = Resource.create({"service.name": "shipment-rating-agent", "service.version": "1.0.0"})
provider = TracerProvider(resource=resource)
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("shipment_rating_agent.tracer")

logger = logging.getLogger("shipment_rating_agent")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


def log_structured(severity: str, message: str, trace_id: Optional[str] = None, **fields: Any) -> None:
    """Emit Google Cloud Logging & Cloud Trace correlated structured JSON log entry."""
    import os

    entry: Dict[str, Any] = {
        "severity": severity.upper(),
        "message": message,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "component": "shipment-rating-agent",
        **fields,
    }
    if trace_id:
        proj = os.getenv("GOOGLE_CLOUD_PROJECT")
        entry["logging.googleapis.com/trace"] = f"projects/{proj}/traces/{trace_id}" if proj else trace_id
    logger.info(json.dumps(entry, default=str))


class TelemetryRegistry:
    """In-memory Cloud Monitoring metric counters, latency distributions, and Cloud Trace span buffer."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.counters: Dict[str, int] = {
            "rating_request_count": 0,
            "rating_success_count": 0,
            "rating_exception_count": 0,
            "missing_data_count": 0,
            "invalid_input_count": 0,
            "tariff_lookup_failure_count": 0,
            "human_approval_count": 0,
            "human_rejection_count": 0,
            "human_override_count": 0,
            "mock_booking_count": 0,
            "model_armor_block_count": 0,
            "cache_hit_count": 0,
            "nl_extraction_count": 0,
            "mcp_tool_call_count": 0,
            "a2a_task_count": 0,
        }
        self.calculation_latencies_ms: Deque[float] = deque(maxlen=500)
        self.approval_turnaround_sec: Deque[float] = deque(maxlen=200)
        self.recent_traces: Deque[Dict[str, Any]] = deque(maxlen=80)

    def increment(self, metric_name: str, amount: int = 1) -> None:
        with self._lock:
            self.counters[metric_name] = self.counters.get(metric_name, 0) + amount

    def record_latency(self, latency_ms: float) -> None:
        with self._lock:
            self.calculation_latencies_ms.append(round(latency_ms, 3))

    def record_approval_time(self, seconds: float) -> None:
        with self._lock:
            self.approval_turnaround_sec.append(round(seconds, 2))

    def record_trace(self, trace_record: Dict[str, Any]) -> None:
        with self._lock:
            self.recent_traces.appendleft(trace_record)

    @contextmanager
    def span(self, span_name: str, attributes: Optional[Dict[str, Any]] = None) -> Iterator[Dict[str, Any]]:
        trace_id = uuid.uuid4().hex
        start = time.perf_counter()
        span_meta: Dict[str, Any] = {
            "trace_id": trace_id,
            "span_name": span_name,
            "attributes": dict(attributes or {}),
            "started_at": datetime.now(timezone.utc).isoformat(),
            "status": "OK",
        }
        with tracer.start_as_current_span(span_name) as otel_span:
            for k, v in (attributes or {}).items():
                otel_span.set_attribute(k, str(v))
            try:
                yield span_meta
            except Exception as exc:
                span_meta["status"] = "ERROR"
                span_meta["error"] = str(exc)
                otel_span.record_exception(exc)
                raise
            finally:
                elapsed_ms = round((time.perf_counter() - start) * 1000.0, 3)
                span_meta["duration_ms"] = elapsed_ms
                self.record_trace(span_meta)

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            lats = list(self.calculation_latencies_ms)
            p50 = round(statistics.median(lats), 2) if lats else 0.0
            p95 = round(sorted(lats)[int(len(lats) * 0.95) - 1], 2) if len(lats) >= 2 else p50
            avg_lat = round(statistics.mean(lats), 2) if lats else 0.0
            approvals = list(self.approval_turnaround_sec)
            avg_approval = round(statistics.mean(approvals), 2) if approvals else 0.0
            req_total = self.counters["rating_request_count"]
            exc_rate = round((self.counters["rating_exception_count"] / req_total) * 100, 1) if req_total else 0.0
            return {
                "counters": dict(self.counters),
                "kpis": {
                    "avg_calculation_latency_ms": avg_lat,
                    "p50_calculation_latency_ms": p50,
                    "p95_calculation_latency_ms": p95,
                    "avg_quote_approval_seconds": avg_approval,
                    "exception_rate_pct": exc_rate,
                    "sla_under_5s_met": p95 < 5000.0,
                },
                "recent_traces": list(self.recent_traces)[:25],
            }


telemetry = TelemetryRegistry()
