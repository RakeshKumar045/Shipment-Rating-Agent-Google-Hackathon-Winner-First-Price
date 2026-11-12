"""Authoritative Pydantic v2 data schemas for Shipment Rating, Tariffs, HITL, MCP & A2A."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class QuoteStatus(str, Enum):
    RECEIVED = "RECEIVED"
    VALIDATING_INPUTS = "VALIDATING_INPUTS"
    MISSING_DATA = "MISSING_DATA"
    INVALID_INPUT = "INVALID_INPUT"
    HUMAN_REVIEW_REQUIRED = "HUMAN_REVIEW_REQUIRED"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    OVERRIDDEN = "OVERRIDDEN"
    REJECTED = "REJECTED"
    BOOKED = "BOOKED"


class UserRole(str, Enum):
    CSR = "CSR"
    RATING_SPECIALIST = "RATING_SPECIALIST"
    ADMIN = "ADMIN"
    AUDITOR = "AUDITOR"


class PackageInput(BaseModel):
    package_id: Optional[str] = None
    quantity: int = Field(default=1, ge=1)
    # Imperial fields
    length_in: Optional[float] = None
    width_in: Optional[float] = None
    height_in: Optional[float] = None
    actual_weight_lb: Optional[float] = None
    # Metric fields (automatically normalized when present or package_units == METRIC)
    length_cm: Optional[float] = None
    width_cm: Optional[float] = None
    height_cm: Optional[float] = None
    actual_weight_kg: Optional[float] = None


class NormalizedPackage(BaseModel):
    package_id: str
    quantity: int = 1
    length_in: float
    width_in: float
    height_in: float
    actual_weight_lb: float
    dimensional_weight_lb: float
    package_billable_weight_lb: int
    unit_converted: bool = False


class ShipmentRequestInput(BaseModel):
    shipment_id: Optional[str] = None
    customer_id: str = "CUST-001"
    origin_postal_code: Optional[str] = ""
    destination_postal_code: Optional[str] = ""
    origin_country: str = "US"
    destination_country: str = "US"
    service_level: Optional[str] = "STANDARD"
    commodity_type: str = "GENERAL"
    package_units: str = "IMPERIAL"  # IMPERIAL | METRIC
    packages: List[PackageInput] = Field(default_factory=list)
    residential_delivery: Optional[bool] = False
    oversize_handling: Optional[bool] = False
    customer_tariff_override: Optional[str] = None
    ship_date: Optional[str] = None
    request_note: Optional[str] = None


class NaturalLanguageRatingRequest(BaseModel):
    request_id: Optional[str] = None
    customer_id: str = "CUST-001"
    text: str = Field(..., min_length=3, max_length=4000)
    auto_calculate: bool = True


class ExceptionRecord(BaseModel):
    exception_id: str
    type: str
    field: Optional[str] = None
    value: Optional[Any] = None
    severity: str = "HIGH"
    message: str
    remediation_hint: Optional[str] = None
    status: str = "OPEN"


class ChargeLine(BaseModel):
    code: str
    type: str  # BASE | DISCOUNT | MINIMUM_ADJUSTMENT | FUEL | ACCESSORIAL | OVERRIDE
    description: str
    amount: float
    rule_id: str
    tariff_id: Optional[str] = None
    tariff_version: Optional[str] = None
    formula_detail: str


class EvidenceCitation(BaseModel):
    category: str  # ZONE | TARIFF | FUEL | ACCESSORIAL | SEMANTIC_CLAUSE
    rule_id: str
    source_file: str
    source_record: str
    tariff_version: Optional[str] = None
    effective_date: Optional[str] = None
    detail: str
    similarity_score: Optional[float] = None


class CalculationBreakdown(BaseModel):
    zone: int
    zone_rule_id: str
    tariff_id: str
    tariff_version: str
    dimensional_divisor: float
    rounding_rule: str
    packages: List[NormalizedPackage]
    total_actual_weight_lb: float
    total_dimensional_weight_lb: float
    billable_weight_lb: int
    weight_break: str
    weight_break_rule_id: str
    base_rate: float
    discount_percentage: float
    discounted_base: float
    minimum_charge: float
    minimum_charge_applied: bool
    adjusted_base: float
    fuel_index_id: str
    fuel_percentage: float
    fuel_charge: float
    residential_charge: float
    oversize_charge: float
    accessorial_total: float
    total_amount: float
    currency: str = "USD"


class QuoteResponse(BaseModel):
    quote_id: str
    request_id: str
    shipment_id: str
    customer_id: str
    status: QuoteStatus
    requires_human_review: bool = False
    zone: Optional[int] = None
    billable_weight_lb: Optional[int] = None
    total_amount: Optional[float] = None
    currency: str = "USD"
    tariff_id: Optional[str] = None
    tariff_version: Optional[str] = None
    charges: List[ChargeLine] = Field(default_factory=list)
    breakdown: Optional[CalculationBreakdown] = None
    evidence: List[EvidenceCitation] = Field(default_factory=list)
    exceptions: List[ExceptionRecord] = Field(default_factory=list)
    explanation: str = ""
    ai_metadata: Dict[str, Any] = Field(default_factory=dict)
    workflow_trace: List[Dict[str, Any]] = Field(default_factory=list)
    security_checks: Dict[str, Any] = Field(default_factory=dict)
    cache_hit: bool = False
    approved_by: Optional[str] = None
    approval_comment: Optional[str] = None
    booking_reference: Optional[str] = None
    created_at: str
    updated_at: str


class OverrideItem(BaseModel):
    field: str  # oversize_charge | residential_charge | adjusted_base | total_amount
    new_value: float = Field(ge=0.0)
    reason: str = Field(..., min_length=5, description="Mandatory audit reason for specialist override")


class ApprovalDecisionInput(BaseModel):
    action: str = Field(..., description="APPROVE | REJECT | OVERRIDE")
    reviewer: str = Field(default="rating.specialist@company.com")
    comment: str = Field(default="Verified against tariff evidence.")
    overrides: List[OverrideItem] = Field(default_factory=list)


class MissingDataCorrectionInput(BaseModel):
    updated_shipment: ShipmentRequestInput
    submitted_by: str = "csr.agent@company.com"
    note: str = "Provided missing shipment information."


class BookingResponse(BaseModel):
    booking_id: str
    quote_id: str
    shipment_id: str
    carrier_code: str
    service_level: str
    booked_amount: float
    currency: str
    booking_status: str
    booked_at: str
    confirmation_message: str


class DecisionLogRecord(BaseModel):
    log_id: str
    quote_id: str
    shipment_id: str
    actor: str
    actor_role: str
    event_type: str
    previous_status: Optional[str] = None
    new_status: str
    tariff_version: Optional[str] = None
    rules_invoked: List[str] = Field(default_factory=list)
    payload_snapshot: Dict[str, Any] = Field(default_factory=dict)
    prev_hash: str
    record_hash: str
    timestamp: str
