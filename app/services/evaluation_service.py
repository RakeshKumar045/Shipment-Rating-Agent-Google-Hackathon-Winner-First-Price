"""Optimize Pillar: Automated Benchmark Evaluation & ROI Simulation Engine.

Executes all synthetic & live test suites:
- 12 Standard Shipments (`shipments.json` vs `expected_results.json`)
- 12 Additional Shipments (`additional_shipments.json` vs `additional_expected_results.json`)
- 4 Invalid Validation Cases (`invalid_shipments.json`)
- 8 Natural Language Requests (`natural_language_requests.json`)
"""

from __future__ import annotations

import json
import statistics
import time
from typing import Any, Dict, List

from app.agent.workflow import orchestrator
from app.config import get_settings
from app.models.schemas import NaturalLanguageRatingRequest, QuoteStatus, ShipmentRequestInput


class BenchmarkEvaluationService:
    def __init__(self) -> None:
        self.settings = get_settings()

    def run_full_benchmark(self) -> Dict[str, Any]:
        data_dir = self.settings.data_dir
        results: List[Dict[str, Any]] = []
        latencies_ms: List[float] = []

        # 1. Standard 12 + Additional 12 Shipments
        suites = [
            ("STANDARD_SUITE", "shipments.json", "expected_results.json"),
            ("EXTENDED_SUITE", "additional_shipments.json", "additional_expected_results.json"),
        ]
        for suite_name, ship_file, exp_file in suites:
            shipments = json.loads((data_dir / ship_file).read_text(encoding="utf-8"))
            expected_map = {
                e["shipment_id"]: e
                for e in json.loads((data_dir / exp_file).read_text(encoding="utf-8"))
            }
            for s in shipments:
                sid = s["shipment_id"]
                exp = expected_map[sid]
                t0 = time.perf_counter()
                quote = orchestrator.execute_structured_rating(
                    ShipmentRequestInput.model_validate(s),
                    actor="benchmark.runner@ttlh-logistics.com",
                    actor_role="AUDITOR",
                    bypass_cache=True,
                )
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                latencies_ms.append(elapsed_ms)

                exp_status = exp["status"]
                exp_total = exp.get("total_amount")
                variance = (
                    round(abs((quote.total_amount or 0.0) - float(exp_total)), 2)
                    if exp_total is not None and quote.total_amount is not None
                    else (0.0 if exp_total is None and quote.total_amount is None else 999.99)
                )
                passed = (quote.status.value == exp_status) and (variance == 0.0)

                results.append(
                    {
                        "suite": suite_name,
                        "case_id": sid,
                        "expected_status": exp_status,
                        "actual_status": quote.status.value,
                        "expected_total": exp_total,
                        "actual_total": quote.total_amount,
                        "variance_usd": variance,
                        "latency_ms": elapsed_ms,
                        "passed": passed,
                    }
                )

        # 2. Invalid Shipments (4 cases)
        invalid_cases = json.loads((data_dir / "invalid_shipments.json").read_text(encoding="utf-8"))
        for inv in invalid_cases:
            sid = inv["shipment_id"]
            t0 = time.perf_counter()
            quote = orchestrator.execute_structured_rating(
                ShipmentRequestInput.model_validate(inv),
                actor="benchmark.runner@ttlh-logistics.com",
                actor_role="AUDITOR",
                bypass_cache=True,
            )
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            latencies_ms.append(elapsed_ms)
            passed = quote.status in {QuoteStatus.INVALID_INPUT, QuoteStatus.MISSING_DATA} and quote.total_amount is None
            results.append(
                {
                    "suite": "VALIDATION_GUARD_SUITE",
                    "case_id": sid,
                    "expected_status": "INVALID_OR_MISSING",
                    "actual_status": quote.status.value,
                    "expected_total": None,
                    "actual_total": quote.total_amount,
                    "variance_usd": 0.0 if passed else 999.99,
                    "latency_ms": elapsed_ms,
                    "passed": passed,
                }
            )

        # 3. Natural Language Extraction & Rating Suite (8 cases)
        nl_cases = json.loads((data_dir / "natural_language_requests.json").read_text(encoding="utf-8"))
        for nlr in nl_cases:
            rid = nlr["request_id"]
            t0 = time.perf_counter()
            quote = orchestrator.execute_natural_language_rating(
                NaturalLanguageRatingRequest(request_id=rid, text=nlr["text"]),
                actor="benchmark.runner@ttlh-logistics.com",
                actor_role="AUDITOR",
            )
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            latencies_ms.append(elapsed_ms)

            exp_nl_status = nlr["expected_status"]
            if exp_nl_status in {"EXTRACTED", "EXTRACTED_AND_NORMALIZED"}:
                passed = quote.status == QuoteStatus.PENDING_APPROVAL and quote.total_amount is not None
            elif exp_nl_status == "MISSING_DATA":
                passed = quote.status == QuoteStatus.MISSING_DATA and quote.total_amount is None
            else:
                passed = quote.status == QuoteStatus.HUMAN_REVIEW_REQUIRED and quote.total_amount is None

            results.append(
                {
                    "suite": "NATURAL_LANGUAGE_SUITE",
                    "case_id": rid,
                    "expected_status": exp_nl_status,
                    "actual_status": quote.status.value,
                    "expected_total": None,
                    "actual_total": quote.total_amount,
                    "variance_usd": 0.0,
                    "latency_ms": elapsed_ms,
                    "passed": passed,
                }
            )

        total_cases = len(results)
        passed_cases = sum(1 for r in results if r["passed"])
        accuracy_pct = round((passed_cases / total_cases) * 100.0, 2) if total_cases else 0.0
        max_variance = max((r["variance_usd"] for r in results if r["expected_total"] is not None), default=0.0)
        avg_latency_ms = round(statistics.mean(latencies_ms), 2) if latencies_ms else 0.0

        # Pilot ROI Hypothesis Calculator (Baseline: 8 min = 480s manual tariff lookup per shipment)
        manual_baseline_sec = 480.0
        agent_assist_review_sec = 45.0 + (avg_latency_ms / 1000.0)
        time_reduction_pct = round(((manual_baseline_sec - agent_assist_review_sec) / manual_baseline_sec) * 100.0, 1)

        return {
            "summary": {
                "total_test_cases": total_cases,
                "passed_cases": passed_cases,
                "failed_cases": total_cases - passed_cases,
                "first_pass_accuracy_pct": accuracy_pct,
                "target_hypothesis_95pct_met": accuracy_pct >= 95.0,
                "max_price_variance_usd": max_variance,
                "avg_execution_latency_ms": avg_latency_ms,
                "estimated_rating_time_reduction_pct": time_reduction_pct,
            },
            "cases": results,
        }


evaluation_service = BenchmarkEvaluationService()
