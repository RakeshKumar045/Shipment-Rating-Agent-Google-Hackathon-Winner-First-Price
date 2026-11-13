"""Full 36-Scenario Benchmark Suite Verification Test."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_all_36_benchmark_and_nl_scenarios_pass_with_zero_variance():
    with TestClient(app) as client:
        client.post("/api/v1/admin/reset-seed", headers={"X-User-Role": "ADMIN"})
        resp = client.post("/api/v1/evaluation/run-benchmark", headers={"X-User-Role": "AUDITOR"})
        assert resp.status_code == 200
        report = resp.json()
        summary = report["summary"]
        failed = [c for c in report["cases"] if not c["passed"]]
        assert failed == [], f"Unexpected benchmark failures: {failed}"
        assert summary["total_test_cases"] == 36
        assert summary["first_pass_accuracy_pct"] == 100.0
        assert summary["max_price_variance_usd"] == 0.0
        assert summary["target_hypothesis_95pct_met"] is True
