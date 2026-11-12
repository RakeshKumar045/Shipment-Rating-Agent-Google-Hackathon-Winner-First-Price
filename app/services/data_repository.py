"""Unified Data Repository supporting Cloud SQL / SQLite, Cache Tiers & Real-Time Evaluation Uploads."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import desc, select

from app.cache.cache_manager import cache_registry
from app.db.database import get_db_session
from app.db.orm_models import (
    AccessorialRuleORM,
    ApprovalActionORM,
    CustomerORM,
    DecisionLogORM,
    FuelIndexORM,
    QuoteORM,
    TariffORM,
    ZoneMappingORM,
)
from app.models.schemas import DecisionLogRecord, QuoteResponse
from app.security.guardrails import compute_audit_hash


class DataRepository:
    """Authoritative data access layer with transparent LRU+TTL caching and real-time ingestion."""

    def __init__(self) -> None:
        self._data_version_counter = 1

    @property
    def data_version_tag(self) -> str:
        return f"v{self._data_version_counter}"

    def bump_data_version(self) -> Dict[str, Any]:
        self._data_version_counter += 1
        flushed = cache_registry.invalidate_pricing_caches()
        return {"data_version_tag": self.data_version_tag, "cache_flushed": flushed}

    # --- Reference Data Queries ---

    def get_customer(self, customer_id: str) -> Optional[Dict[str, Any]]:
        with get_db_session() as db:
            row = db.get(CustomerORM, customer_id)
            if not row:
                return None
            return {
                "customer_id": row.customer_id,
                "customer_name": row.customer_name,
                "currency": row.currency,
                "active": row.active,
                "default_service_level": row.default_service_level,
                "tariff_id": row.tariff_id,
            }

    def list_customers(self) -> List[Dict[str, Any]]:
        with get_db_session() as db:
            rows = db.scalars(select(CustomerORM).order_by(CustomerORM.customer_id)).all()
            return [
                {
                    "customer_id": r.customer_id,
                    "customer_name": r.customer_name,
                    "currency": r.currency,
                    "active": r.active,
                    "default_service_level": r.default_service_level,
                    "tariff_id": r.tariff_id,
                }
                for r in rows
            ]

    def lookup_zone(self, origin_prefix: str, destination_prefix: str) -> Optional[Tuple[int, str]]:
        cache_key = f"{origin_prefix}:{destination_prefix}"
        cached = cache_registry.zone_cache.get(cache_key)
        if cached is not None:
            return cached

        with get_db_session() as db:
            stmt = select(ZoneMappingORM).where(
                ZoneMappingORM.origin_prefix == origin_prefix,
                ZoneMappingORM.destination_prefix == destination_prefix,
            )
            row = db.scalars(stmt).first()
            if not row:
                return None
            result = (row.zone, row.source_rule)
            cache_registry.zone_cache.set(cache_key, result)
            return result

    def list_zones(self) -> List[Dict[str, Any]]:
        with get_db_session() as db:
            rows = db.scalars(select(ZoneMappingORM).order_by(ZoneMappingORM.origin_prefix, ZoneMappingORM.destination_prefix)).all()
            return [
                {
                    "origin_prefix": r.origin_prefix,
                    "destination_prefix": r.destination_prefix,
                    "zone": r.zone,
                    "source_rule": r.source_rule,
                }
                for r in rows
            ]

    def get_customer_tariffs(self, customer_id: str, service_level: Optional[str] = None) -> List[Dict[str, Any]]:
        cache_key = f"{customer_id}:{service_level or '*'}"
        cached = cache_registry.tariff_cache.get(cache_key)
        if cached is not None:
            return cached

        with get_db_session() as db:
            stmt = select(TariffORM).where(TariffORM.customer_id == customer_id)
            if service_level:
                stmt = stmt.where(TariffORM.service_level == service_level.upper())
            rows = db.scalars(stmt).all()
            result = [
                {
                    "tariff_id": r.tariff_id,
                    "customer_id": r.customer_id,
                    "version": r.version,
                    "effective_from": r.effective_from,
                    "effective_to": r.effective_to,
                    "currency": r.currency,
                    "service_level": r.service_level,
                    "dimensional_divisor": r.dimensional_divisor,
                    "rounding_rule": r.rounding_rule,
                    "discount_percentage": r.discount_percentage,
                    "minimum_charge": r.minimum_charge,
                    "fuel_applicable": r.fuel_applicable,
                    "weight_breaks": r.weight_breaks_json,
                }
                for r in rows
            ]
            cache_registry.tariff_cache.set(cache_key, result)
            return result

    def list_tariffs(self) -> List[Dict[str, Any]]:
        with get_db_session() as db:
            rows = db.scalars(select(TariffORM).order_by(TariffORM.tariff_id)).all()
            return [
                {
                    "tariff_id": r.tariff_id,
                    "customer_id": r.customer_id,
                    "version": r.version,
                    "effective_from": r.effective_from,
                    "effective_to": r.effective_to,
                    "currency": r.currency,
                    "service_level": r.service_level,
                    "dimensional_divisor": r.dimensional_divisor,
                    "rounding_rule": r.rounding_rule,
                    "discount_percentage": r.discount_percentage,
                    "minimum_charge": r.minimum_charge,
                    "fuel_applicable": r.fuel_applicable,
                    "weight_breaks": r.weight_breaks_json,
                }
                for r in rows
            ]

    def get_active_fuel_index(self) -> Dict[str, Any]:
        with get_db_session() as db:
            row = db.scalars(select(FuelIndexORM).order_by(desc(FuelIndexORM.effective_date))).first()
            if not row:
                return {
                    "fuel_index_id": "FUEL-DEFAULT",
                    "effective_date": "2025-01-01",
                    "fuel_percentage": 18.5,
                    "currency": "USD",
                    "source": "Default fallback",
                    "rule_id": "FUEL-DEFAULT",
                }
            return {
                "fuel_index_id": row.fuel_index_id,
                "effective_date": row.effective_date,
                "fuel_percentage": row.fuel_percentage,
                "currency": row.currency,
                "source": row.source,
                "rule_id": row.rule_id,
            }

    def get_accessorial_rules(self) -> List[Dict[str, Any]]:
        with get_db_session() as db:
            rows = db.scalars(select(AccessorialRuleORM)).all()
            return [
                {
                    "accessorial_code": r.accessorial_code,
                    "description": r.description,
                    "amount": r.amount,
                    "eligibility": r.eligibility_json,
                    "fuel_applicable": r.fuel_applicable,
                    "requires_human_review": r.requires_human_review,
                    "rule_id": r.rule_id,
                }
                for r in rows
            ]

    # --- Real-Time Evaluation Dynamic Ingestion ---

    def upsert_tariffs_realtime(self, tariffs_payload: List[Dict[str, Any]]) -> Dict[str, Any]:
        with get_db_session() as db:
            for t in tariffs_payload:
                db.merge(
                    TariffORM(
                        tariff_id=t["tariff_id"],
                        customer_id=t["customer_id"],
                        version=t.get("version", "V-LIVE"),
                        effective_from=t.get("effective_from", "2025-01-01"),
                        effective_to=t.get("effective_to", "2028-12-31"),
                        currency=t.get("currency", "USD"),
                        service_level=t.get("service_level", "STANDARD").upper(),
                        dimensional_divisor=float(t.get("dimensional_divisor", 139)),
                        rounding_rule=t.get("rounding_rule", "CEILING"),
                        discount_percentage=float(t.get("discount_percentage", 0.0)),
                        minimum_charge=float(t.get("minimum_charge", 0.0)),
                        fuel_applicable=bool(t.get("fuel_applicable", True)),
                        weight_breaks_json=t["weight_breaks"],
                    )
                )
                # Ensure customer exists if new real-time customer ID is introduced
                existing_cust = db.get(CustomerORM, t["customer_id"])
                if not existing_cust:
                    db.merge(
                        CustomerORM(
                            customer_id=t["customer_id"],
                            customer_name=f"Real-Time Customer {t['customer_id']}",
                            currency=t.get("currency", "USD"),
                            active=True,
                            default_service_level=t.get("service_level", "STANDARD").upper(),
                            tariff_id=t["tariff_id"],
                        )
                    )
        meta = self.bump_data_version()
        return {"upserted_tariffs": len(tariffs_payload), **meta}

    def replace_zones_from_csv_text(self, csv_text: str) -> Dict[str, Any]:
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        rows = list(reader)
        with get_db_session() as db:
            db.query(ZoneMappingORM).delete()
            db.flush()
            for r in rows:
                db.add(
                    ZoneMappingORM(
                        origin_prefix=str(r["origin_prefix"]).strip(),
                        destination_prefix=str(r["destination_prefix"]).strip(),
                        zone=int(r["zone"]),
                        source_rule=str(r.get("source_rule") or f"ZONE-{r['origin_prefix']}-{r['destination_prefix']}").strip(),
                    )
                )
        meta = self.bump_data_version()
        return {"loaded_zone_rows": len(rows), **meta}

    def upsert_fuel_realtime(self, fuel_payload: Dict[str, Any]) -> Dict[str, Any]:
        with get_db_session() as db:
            db.merge(
                FuelIndexORM(
                    fuel_index_id=fuel_payload["fuel_index_id"],
                    effective_date=fuel_payload.get("effective_date", datetime.now(timezone.utc).date().isoformat()),
                    fuel_percentage=float(fuel_payload["fuel_percentage"]),
                    currency=fuel_payload.get("currency", "USD"),
                    source=fuel_payload.get("source", "Real-Time Evaluation Upload"),
                    rule_id=fuel_payload.get("rule_id", fuel_payload["fuel_index_id"]),
                )
            )
        meta = self.bump_data_version()
        return {"updated_fuel_index": fuel_payload["fuel_index_id"], **meta}

    # --- Quotes, Approvals & Cryptographic Decision Logs ---

    def save_quote(self, quote: QuoteResponse, raw_shipment: Dict[str, Any]) -> None:
        with get_db_session() as db:
            db.merge(
                QuoteORM(
                    quote_id=quote.quote_id,
                    request_id=quote.request_id,
                    shipment_id=quote.shipment_id,
                    customer_id=quote.customer_id,
                    tariff_id=quote.tariff_id,
                    tariff_version=quote.tariff_version,
                    quote_status=quote.status.value,
                    requires_human_review=quote.requires_human_review,
                    zone=quote.zone,
                    billable_weight_lb=quote.billable_weight_lb,
                    total_amount=quote.total_amount,
                    currency=quote.currency,
                    shipment_data=raw_shipment,
                    quote_payload=quote.model_dump(mode="json"),
                    approved_by=quote.approved_by,
                    approval_comment=quote.approval_comment,
                    booking_reference=quote.booking_reference,
                    created_at=quote.created_at,
                    updated_at=quote.updated_at,
                )
            )

    def get_quote(self, quote_id: str) -> Optional[Tuple[QuoteResponse, Dict[str, Any]]]:
        with get_db_session() as db:
            row = db.get(QuoteORM, quote_id)
            if not row:
                return None
            return QuoteResponse.model_validate(row.quote_payload), row.shipment_data

    def list_quotes(self, status_filter: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        with get_db_session() as db:
            stmt = select(QuoteORM).order_by(desc(QuoteORM.updated_at)).limit(limit)
            if status_filter:
                stmt = stmt.where(QuoteORM.quote_status == status_filter.upper())
            rows = db.scalars(stmt).all()
            return [r.quote_payload for r in rows]

    def record_approval_action(
        self,
        quote_id: str,
        shipment_id: str,
        reviewer: str,
        reviewer_role: str,
        action: str,
        comment: str,
        overrides: List[Dict[str, Any]],
    ) -> str:
        approval_id = f"APR-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        with get_db_session() as db:
            db.add(
                ApprovalActionORM(
                    approval_id=approval_id,
                    quote_id=quote_id,
                    shipment_id=shipment_id,
                    reviewer=reviewer,
                    reviewer_role=reviewer_role,
                    action=action,
                    comment=comment,
                    override_applied=bool(overrides),
                    overrides_json=overrides,
                    timestamp=now,
                )
            )
        return approval_id

    def append_decision_log(
        self,
        quote_id: str,
        shipment_id: str,
        actor: str,
        actor_role: str,
        event_type: str,
        previous_status: Optional[str],
        new_status: str,
        tariff_version: Optional[str],
        rules_invoked: List[str],
        payload_snapshot: Dict[str, Any],
    ) -> DecisionLogRecord:
        now = datetime.now(timezone.utc).isoformat()
        log_id = f"DLG-{uuid.uuid4().hex[:10].upper()}"
        with get_db_session() as db:
            last_row = db.scalars(select(DecisionLogORM).order_by(desc(DecisionLogORM.timestamp), desc(DecisionLogORM.log_id)).limit(1)).first()
            prev_hash = last_row.record_hash if last_row else "GENESIS_00000000000000000000000000000000"
            hash_body = {
                "log_id": log_id,
                "quote_id": quote_id,
                "shipment_id": shipment_id,
                "actor": actor,
                "actor_role": actor_role,
                "event_type": event_type,
                "previous_status": previous_status,
                "new_status": new_status,
                "tariff_version": tariff_version,
                "rules_invoked": rules_invoked,
                "timestamp": now,
            }
            record_hash = compute_audit_hash(prev_hash, hash_body)
            orm_entry = DecisionLogORM(
                log_id=log_id,
                quote_id=quote_id,
                shipment_id=shipment_id,
                actor=actor,
                actor_role=actor_role,
                event_type=event_type,
                previous_status=previous_status,
                new_status=new_status,
                tariff_version=tariff_version,
                rules_invoked=rules_invoked,
                payload_snapshot=payload_snapshot,
                prev_hash=prev_hash,
                record_hash=record_hash,
                timestamp=now,
            )
            db.add(orm_entry)
            return DecisionLogRecord(
                log_id=log_id,
                quote_id=quote_id,
                shipment_id=shipment_id,
                actor=actor,
                actor_role=actor_role,
                event_type=event_type,
                previous_status=previous_status,
                new_status=new_status,
                tariff_version=tariff_version,
                rules_invoked=rules_invoked,
                payload_snapshot=payload_snapshot,
                prev_hash=prev_hash,
                record_hash=record_hash,
                timestamp=now,
            )

    def list_decision_logs(self, quote_id: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        with get_db_session() as db:
            stmt = select(DecisionLogORM).order_by(desc(DecisionLogORM.timestamp)).limit(limit)
            if quote_id:
                stmt = stmt.where(DecisionLogORM.quote_id == quote_id)
            rows = db.scalars(stmt).all()
            return [
                {
                    "log_id": r.log_id,
                    "quote_id": r.quote_id,
                    "shipment_id": r.shipment_id,
                    "actor": r.actor,
                    "actor_role": r.actor_role,
                    "event_type": r.event_type,
                    "previous_status": r.previous_status,
                    "new_status": r.new_status,
                    "tariff_version": r.tariff_version,
                    "rules_invoked": r.rules_invoked,
                    "payload_snapshot": r.payload_snapshot,
                    "prev_hash": r.prev_hash,
                    "record_hash": r.record_hash,
                    "timestamp": r.timestamp,
                }
                for r in rows
            ]


repo = DataRepository()
