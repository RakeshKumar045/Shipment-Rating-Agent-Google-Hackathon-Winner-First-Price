"""Unit tests for Authoritative Deterministic Rating Engine & ChatGPT Dummy Data Regression Fixes."""

from __future__ import annotations

import pytest

from app.db.database import init_and_seed_db
from app.models.schemas import PackageInput, QuoteStatus, ShipmentRequestInput
from app.services.rating_engine import DeterministicRatingEngine


@pytest.fixture(scope="module", autouse=True)
def setup_seed():
    init_and_seed_db(force_reload=True)


def test_standard_residential_dim_weight_governs_shp_1001():
    engine = DeterministicRatingEngine()
    req = ShipmentRequestInput(
        shipment_id="SHP-1001",
        customer_id="CUST-001",
        origin_postal_code="10001",
        destination_postal_code="60601",
        service_level="STANDARD",
        residential_delivery=True,
        packages=[PackageInput(length_in=24, width_in=18, height_in=16, actual_weight_lb=42)],
    )
    out = engine.evaluate_shipment(req)
    assert out.status == QuoteStatus.PENDING_APPROVAL
    assert out.breakdown is not None
    assert out.breakdown.zone == 2
    assert out.breakdown.total_dimensional_weight_lb == 49.73
    assert out.breakdown.billable_weight_lb == 50
    assert out.breakdown.adjusted_base == 39.90
    assert out.breakdown.fuel_charge == 7.38
    assert out.breakdown.residential_charge == 5.00
    assert out.breakdown.total_amount == 52.28


def test_minimum_charge_floor_enforced_regression_shp_1004_and_1008():
    """Verifies fix for ChatGPT dummy data bug where minimum_charge ($18.00) was forgotten."""
    engine = DeterministicRatingEngine()
    req = ShipmentRequestInput(
        shipment_id="SHP-1004",
        customer_id="CUST-001",
        origin_postal_code="10001",
        destination_postal_code="10002",
        service_level="STANDARD",
        packages=[PackageInput(length_in=10, width_in=10, height_in=10, actual_weight_lb=3)],
    )
    out = engine.evaluate_shipment(req)
    assert out.breakdown is not None
    assert out.breakdown.discounted_base == 13.30
    assert out.breakdown.minimum_charge_applied is True
    assert out.breakdown.adjusted_base == 18.00
    assert out.breakdown.fuel_charge == 3.33
    assert out.breakdown.total_amount == 21.33


def test_metric_normalization_shp_2009():
    engine = DeterministicRatingEngine()
    req = ShipmentRequestInput(
        shipment_id="SHP-2009",
        customer_id="CUST-001",
        origin_postal_code="10001",
        destination_postal_code="60601",
        package_units="METRIC",
        packages=[PackageInput(length_cm=30, width_cm=20, height_cm=15, actual_weight_kg=10)],
    )
    out = engine.evaluate_shipment(req)
    assert out.status == QuoteStatus.PENDING_APPROVAL
    assert out.breakdown is not None
    assert out.breakdown.billable_weight_lb == 23
    assert out.breakdown.total_amount == 47.28


def test_conflicting_tariffs_route_to_human_review():
    engine = DeterministicRatingEngine()
    req = ShipmentRequestInput(
        shipment_id="SHP-CONFLICT",
        customer_id="CUST-004",
        origin_postal_code="10001",
        destination_postal_code="60601",
        packages=[PackageInput(length_in=10, width_in=10, height_in=10, actual_weight_lb=8)],
    )
    out = engine.evaluate_shipment(req)
    assert out.status == QuoteStatus.HUMAN_REVIEW_REQUIRED
    assert any(e.type == "CONFLICTING_TARIFF_RULES" for e in out.exceptions)
