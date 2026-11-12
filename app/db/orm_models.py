"""SQLAlchemy 2.x ORM Models compatible with Cloud SQL PostgreSQL and SQLite."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import Boolean, Float, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import JSON


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Base(DeclarativeBase):
    pass


class CustomerORM(Base):
    __tablename__ = "customers"

    customer_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    customer_name: Mapped[str] = mapped_column(String(200))
    currency: Mapped[str] = mapped_column(String(10), default="USD")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    default_service_level: Mapped[str] = mapped_column(String(50), default="STANDARD")
    tariff_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)


class TariffORM(Base):
    __tablename__ = "tariffs"

    tariff_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(50), index=True)
    version: Mapped[str] = mapped_column(String(30))
    effective_from: Mapped[str] = mapped_column(String(30))
    effective_to: Mapped[str] = mapped_column(String(30))
    currency: Mapped[str] = mapped_column(String(10), default="USD")
    service_level: Mapped[str] = mapped_column(String(50), index=True)
    dimensional_divisor: Mapped[float] = mapped_column(Float, default=139.0)
    rounding_rule: Mapped[str] = mapped_column(String(30), default="CEILING")
    discount_percentage: Mapped[float] = mapped_column(Float, default=0.0)
    minimum_charge: Mapped[float] = mapped_column(Float, default=0.0)
    fuel_applicable: Mapped[bool] = mapped_column(Boolean, default=True)
    weight_breaks_json: Mapped[Any] = mapped_column(JSON)


class ZoneMappingORM(Base):
    __tablename__ = "zone_tables"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    origin_prefix: Mapped[str] = mapped_column(String(10), index=True)
    destination_prefix: Mapped[str] = mapped_column(String(10), index=True)
    zone: Mapped[int] = mapped_column(Integer)
    source_rule: Mapped[str] = mapped_column(String(80))


class FuelIndexORM(Base):
    __tablename__ = "fuel_indices"

    fuel_index_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    effective_date: Mapped[str] = mapped_column(String(30))
    fuel_percentage: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(10), default="USD")
    source: Mapped[str] = mapped_column(String(200))
    rule_id: Mapped[str] = mapped_column(String(80))


class AccessorialRuleORM(Base):
    __tablename__ = "accessorial_rules"

    accessorial_code: Mapped[str] = mapped_column(String(50), primary_key=True)
    description: Mapped[str] = mapped_column(String(200))
    amount: Mapped[float] = mapped_column(Float)
    eligibility_json: Mapped[Dict[str, Any]] = mapped_column(JSON)
    fuel_applicable: Mapped[bool] = mapped_column(Boolean, default=False)
    requires_human_review: Mapped[bool] = mapped_column(Boolean, default=False)
    rule_id: Mapped[str] = mapped_column(String(80))


class QuoteORM(Base):
    __tablename__ = "quotes"

    quote_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(60), index=True)
    shipment_id: Mapped[str] = mapped_column(String(60), index=True)
    customer_id: Mapped[str] = mapped_column(String(50), index=True)
    tariff_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    tariff_version: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    quote_status: Mapped[str] = mapped_column(String(40), index=True)
    requires_human_review: Mapped[bool] = mapped_column(Boolean, default=False)
    zone: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    billable_weight_lb: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="USD")
    shipment_data: Mapped[Dict[str, Any]] = mapped_column(JSON)
    quote_payload: Mapped[Dict[str, Any]] = mapped_column(JSON)
    approved_by: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    approval_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    booking_reference: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    created_at: Mapped[str] = mapped_column(String(40), default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(String(40), default=utc_now_iso)


class ApprovalActionORM(Base):
    __tablename__ = "approval_actions"

    approval_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    quote_id: Mapped[str] = mapped_column(String(60), index=True)
    shipment_id: Mapped[str] = mapped_column(String(60))
    reviewer: Mapped[str] = mapped_column(String(120))
    reviewer_role: Mapped[str] = mapped_column(String(40))
    action: Mapped[str] = mapped_column(String(40))
    comment: Mapped[str] = mapped_column(Text)
    override_applied: Mapped[bool] = mapped_column(Boolean, default=False)
    overrides_json: Mapped[Any] = mapped_column(JSON)
    timestamp: Mapped[str] = mapped_column(String(40), default=utc_now_iso)


class DecisionLogORM(Base):
    __tablename__ = "decision_logs"

    log_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    quote_id: Mapped[str] = mapped_column(String(60), index=True)
    shipment_id: Mapped[str] = mapped_column(String(60), index=True)
    actor: Mapped[str] = mapped_column(String(120))
    actor_role: Mapped[str] = mapped_column(String(40))
    event_type: Mapped[str] = mapped_column(String(60))
    previous_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    new_status: Mapped[str] = mapped_column(String(40))
    tariff_version: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    rules_invoked: Mapped[Any] = mapped_column(JSON)
    payload_snapshot: Mapped[Dict[str, Any]] = mapped_column(JSON)
    prev_hash: Mapped[str] = mapped_column(String(64))
    record_hash: Mapped[str] = mapped_column(String(64))
    timestamp: Mapped[str] = mapped_column(String(40), default=utc_now_iso)
