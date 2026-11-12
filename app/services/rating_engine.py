"""Authoritative Deterministic Python Rating Rules Engine.

Core Principle:
"Rules calculate; AI assists." — 100% of unit conversion, dimensional weight,
billable weight, zone lookup, weight-break selection, discount, minimum floor,
fuel surcharge, accessorials, and final quote totals are executed here in Python.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional

from app.config import get_settings
from app.models.schemas import (
    CalculationBreakdown,
    ChargeLine,
    EvidenceCitation,
    ExceptionRecord,
    NormalizedPackage,
    QuoteStatus,
    ShipmentRequestInput,
)
from app.observability.telemetry import telemetry
from app.services.data_repository import DataRepository, repo as default_repo

SERVICE_LEVEL_ALIASES: Dict[str, str] = {
    "STANDARD": "STANDARD",
    "GROUND": "STANDARD",
    "PARCEL": "STANDARD",
    "STD": "STANDARD",
    "EXPRESS": "EXPRESS",
    "NEXT DAY": "EXPRESS",
    "NEXT_DAY": "EXPRESS",
    "OVERNIGHT": "EXPRESS",
    "ECONOMY": "ECONOMY",
    "SAVER": "ECONOMY",
}

CM_PER_INCH = 2.54
LB_PER_KG = 2.20462


def money_round(value: float) -> float:
    """Standard commercial half-up 2-decimal currency rounding."""
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


@dataclass
class DeterministicRatingOutcome:
    status: QuoteStatus
    requires_human_review: bool = False
    breakdown: Optional[CalculationBreakdown] = None
    charges: List[ChargeLine] = field(default_factory=list)
    evidence: List[EvidenceCitation] = field(default_factory=list)
    exceptions: List[ExceptionRecord] = field(default_factory=list)
    normalized_shipment: Dict[str, Any] = field(default_factory=dict)


class DeterministicRatingEngine:
    """Stateless, reproducible, unit-tested pricing engine."""

    def __init__(self, repository: Optional[DataRepository] = None) -> None:
        self.repo = repository or default_repo
        self.settings = get_settings()

    @staticmethod
    def _make_exception(
        exc_type: str,
        message: str,
        field_name: Optional[str] = None,
        value: Any = None,
        severity: str = "HIGH",
        hint: Optional[str] = None,
    ) -> ExceptionRecord:
        return ExceptionRecord(
            exception_id=f"EXC-{uuid.uuid4().hex[:6].upper()}",
            type=exc_type,
            field=field_name,
            value=value,
            severity=severity,
            message=message,
            remediation_hint=hint,
        )

    def normalize_service_level(self, raw_service: Optional[str]) -> str:
        if not raw_service:
            return "STANDARD"
        cleaned = raw_service.strip().upper()
        return SERVICE_LEVEL_ALIASES.get(cleaned, cleaned)

    def validate_and_normalize_inputs(
        self, shipment: ShipmentRequestInput
    ) -> tuple[Optional[QuoteStatus], List[ExceptionRecord], Dict[str, Any]]:
        """Layer 3: Input Validation and Unit Normalization."""
        exceptions: List[ExceptionRecord] = []
        is_invalid = False
        is_missing = False

        origin_zip = (shipment.origin_postal_code or "").strip()
        dest_zip = (shipment.destination_postal_code or "").strip()

        if not origin_zip:
            is_missing = True
            exceptions.append(
                self._make_exception(
                    "MISSING_INPUT",
                    "origin_postal_code is required to determine rating zone.",
                    field_name="origin_postal_code",
                    hint="Supply a valid 5-digit origin postal code (e.g., 10001).",
                )
            )
        elif len(origin_zip) < 3:
            is_invalid = True
            exceptions.append(
                self._make_exception(
                    "INVALID_INPUT",
                    "origin_postal_code must contain at least 3 characters.",
                    field_name="origin_postal_code",
                    value=origin_zip,
                )
            )

        if not dest_zip:
            is_missing = True
            exceptions.append(
                self._make_exception(
                    "MISSING_INPUT",
                    "destination_postal_code is required to determine rating zone.",
                    field_name="destination_postal_code",
                    hint="Supply a valid 5-digit destination postal code (e.g., 60601).",
                )
            )
        elif len(dest_zip) < 3:
            is_invalid = True
            exceptions.append(
                self._make_exception(
                    "INVALID_INPUT",
                    "destination_postal_code must contain at least 3 characters.",
                    field_name="destination_postal_code",
                    value=dest_zip,
                )
            )

        if not shipment.packages:
            is_invalid = True
            exceptions.append(
                self._make_exception(
                    "INVALID_INPUT",
                    "At least one package is required to rate a shipment.",
                    field_name="packages",
                    hint="Add at least one package with length, width, height, and weight.",
                )
            )

        is_metric = (shipment.package_units or "IMPERIAL").strip().upper() == "METRIC"
        normalized_pkgs: List[Dict[str, Any]] = []

        for idx, pkg in enumerate(shipment.packages):
            use_metric = is_metric or any(
                v is not None for v in (pkg.length_cm, pkg.width_cm, pkg.height_cm, pkg.actual_weight_kg)
            )

            raw_l = pkg.length_cm if use_metric and pkg.length_cm is not None else pkg.length_in
            raw_w = pkg.width_cm if use_metric and pkg.width_cm is not None else pkg.width_in
            raw_h = pkg.height_cm if use_metric and pkg.height_cm is not None else pkg.height_in
            raw_wt = pkg.actual_weight_kg if use_metric and pkg.actual_weight_kg is not None else pkg.actual_weight_lb

            dim_fields = [
                ("length_in", raw_l, "Package length"),
                ("width_in", raw_w, "Package width"),
                ("height_in", raw_h, "Package height"),
                ("actual_weight_lb", raw_wt, "Package actual weight"),
            ]
            pkg_has_issue = False
            for fname, fval, label in dim_fields:
                if fval is None:
                    is_missing = True
                    pkg_has_issue = True
                    exceptions.append(
                        self._make_exception(
                            "MISSING_INPUT",
                            f"{label} is required to calculate dimensional and billable weight.",
                            field_name=f"packages[{idx}].{fname}",
                            hint=f"Provide a positive number for packages[{idx}].{fname}.",
                        )
                    )
                elif fval <= 0:
                    is_invalid = True
                    pkg_has_issue = True
                    exceptions.append(
                        self._make_exception(
                            "INVALID_INPUT",
                            f"{fname} must be greater than zero (received {fval}).",
                            field_name=f"packages[{idx}].{fname}",
                            value=fval,
                        )
                    )

            if not pkg_has_issue:
                assert raw_l is not None and raw_w is not None and raw_h is not None and raw_wt is not None
                if use_metric:
                    l_in = round(raw_l / CM_PER_INCH, 2)
                    w_in = round(raw_w / CM_PER_INCH, 2)
                    h_in = round(raw_h / CM_PER_INCH, 2)
                    wt_lb = round(raw_wt * LB_PER_KG, 2)
                else:
                    l_in, w_in, h_in, wt_lb = float(raw_l), float(raw_w), float(raw_h), float(raw_wt)

                if l_in > self.settings.max_single_package_length_in:
                    exceptions.append(
                        self._make_exception(
                            "DIMENSION_LIMIT_EXCEEDED",
                            f"Package length {l_in} in exceeds maximum permitted parcel length ({self.settings.max_single_package_length_in} in).",
                            field_name=f"packages[{idx}].length_in",
                            value=l_in,
                        )
                    )

                normalized_pkgs.append(
                    {
                        "package_id": pkg.package_id or f"PKG-{idx + 1}",
                        "quantity": pkg.quantity,
                        "length_in": l_in,
                        "width_in": w_in,
                        "height_in": h_in,
                        "actual_weight_lb": wt_lb,
                        "unit_converted": use_metric,
                    }
                )

        canonical_service = self.normalize_service_level(shipment.service_level)
        canonical_commodity = (shipment.commodity_type or "GENERAL").strip().upper()

        normalized_dict = {
            "shipment_id": shipment.shipment_id or f"SHP-{uuid.uuid4().hex[:6].upper()}",
            "customer_id": shipment.customer_id.strip(),
            "origin_postal_code": origin_zip,
            "destination_postal_code": dest_zip,
            "service_level": canonical_service,
            "commodity_type": canonical_commodity,
            "residential_delivery": bool(shipment.residential_delivery),
            "oversize_handling": bool(shipment.oversize_handling),
            "customer_tariff_override": shipment.customer_tariff_override,
            "ship_date": shipment.ship_date,
            "packages": normalized_pkgs,
        }

        if is_invalid:
            telemetry.increment("invalid_input_count")
            return QuoteStatus.INVALID_INPUT, exceptions, normalized_dict
        if is_missing:
            telemetry.increment("missing_data_count")
            return QuoteStatus.MISSING_DATA, exceptions, normalized_dict
        if exceptions:
            return QuoteStatus.HUMAN_REVIEW_REQUIRED, exceptions, normalized_dict

        return None, [], normalized_dict

    def _apply_rounding(self, raw_weight: float, rounding_rule: str) -> int:
        rule = (rounding_rule or "CEILING").upper()
        if rule == "CEILING":
            return int(math.ceil(raw_weight))
        if rule == "HALF_UP":
            return int(Decimal(str(raw_weight)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        return int(round(raw_weight))

    def evaluate_shipment(self, shipment: ShipmentRequestInput) -> DeterministicRatingOutcome:
        """Execute full deterministic rating pipeline."""
        early_status, exceptions, norm = self.validate_and_normalize_inputs(shipment)
        if early_status is not None:
            return DeterministicRatingOutcome(
                status=early_status,
                requires_human_review=True,
                exceptions=exceptions,
                normalized_shipment=norm,
            )

        # Business Scope & Escalation Checks (Commodity & Tariff Override)
        if norm["commodity_type"] not in self.settings.supported_commodities:
            exceptions.append(
                self._make_exception(
                    "UNSUPPORTED_COMMODITY",
                    f"Commodity '{norm['commodity_type']}' is outside standard parcel rating scope and requires specialist rating.",
                    field_name="commodity_type",
                    value=norm["commodity_type"],
                    hint="Route to Dangerous Goods / Specialized Freight desk.",
                )
            )
            return DeterministicRatingOutcome(
                status=QuoteStatus.HUMAN_REVIEW_REQUIRED,
                requires_human_review=True,
                exceptions=exceptions,
                normalized_shipment=norm,
            )

        if norm.get("customer_tariff_override"):
            exceptions.append(
                self._make_exception(
                    "TARIFF_OVERRIDE",
                    f"Manual tariff selection ('{norm['customer_tariff_override']}') requires rating specialist approval.",
                    field_name="customer_tariff_override",
                    value=norm["customer_tariff_override"],
                    hint="Rating Specialist must verify legacy contract eligibility.",
                )
            )
            return DeterministicRatingOutcome(
                status=QuoteStatus.HUMAN_REVIEW_REQUIRED,
                requires_human_review=True,
                exceptions=exceptions,
                normalized_shipment=norm,
            )

        # Customer & Tariff Lookup
        customer_id = norm["customer_id"]
        all_customer_tariffs = self.repo.get_customer_tariffs(customer_id)
        if not all_customer_tariffs:
            telemetry.increment("tariff_lookup_failure_count")
            exceptions.append(
                self._make_exception(
                    "TARIFF_NOT_FOUND",
                    f"No active tariff exists for customer '{customer_id}'.",
                    field_name="customer_id",
                    value=customer_id,
                    hint="Configure an active customer tariff or escalate to Commercial Pricing.",
                )
            )
            return DeterministicRatingOutcome(
                status=QuoteStatus.HUMAN_REVIEW_REQUIRED,
                requires_human_review=True,
                exceptions=exceptions,
                normalized_shipment=norm,
            )

        matching_tariffs = [
            t for t in all_customer_tariffs if t["service_level"].upper() == norm["service_level"]
        ]
        if not matching_tariffs:
            telemetry.increment("tariff_lookup_failure_count")
            supported_levels = sorted({t["service_level"] for t in all_customer_tariffs})
            exceptions.append(
                self._make_exception(
                    "UNSUPPORTED_SERVICE_LEVEL",
                    f"Service level '{norm['service_level']}' is not configured in customer '{customer_id}' tariff (supported: {supported_levels}).",
                    field_name="service_level",
                    value=norm["service_level"],
                )
            )
            return DeterministicRatingOutcome(
                status=QuoteStatus.HUMAN_REVIEW_REQUIRED,
                requires_human_review=True,
                exceptions=exceptions,
                normalized_shipment=norm,
            )

        if len(matching_tariffs) > 1:
            conflict_ids = [f"{t['tariff_id']} ({t['version']})" for t in matching_tariffs]
            exceptions.append(
                self._make_exception(
                    "CONFLICTING_TARIFF_RULES",
                    f"Multiple active tariffs matched for customer '{customer_id}' and service '{norm['service_level']}': {', '.join(conflict_ids)}.",
                    field_name="customer_id",
                    value=conflict_ids,
                    hint="Rating Specialist must select the authoritative contract version.",
                )
            )
            return DeterministicRatingOutcome(
                status=QuoteStatus.HUMAN_REVIEW_REQUIRED,
                requires_human_review=True,
                exceptions=exceptions,
                normalized_shipment=norm,
            )

        tariff = matching_tariffs[0]

        # Zone Derivation
        origin_prefix = norm["origin_postal_code"][:3]
        dest_prefix = norm["destination_postal_code"][:3]
        zone_lookup = self.repo.lookup_zone(origin_prefix, dest_prefix)
        if zone_lookup is None:
            exceptions.append(
                self._make_exception(
                    "ZONE_NOT_FOUND",
                    f"Origin/destination prefix pair '{origin_prefix}' -> '{dest_prefix}' cannot be mapped in zone_table.",
                    field_name="origin_postal_code",
                    value=f"{norm['origin_postal_code']}->{norm['destination_postal_code']}",
                    hint="Verify postal code or upload updated geographic zone matrix.",
                )
            )
            return DeterministicRatingOutcome(
                status=QuoteStatus.HUMAN_REVIEW_REQUIRED,
                requires_human_review=True,
                exceptions=exceptions,
                normalized_shipment=norm,
            )

        zone, zone_rule_id = zone_lookup
        evidence: List[EvidenceCitation] = [
            EvidenceCitation(
                category="ZONE",
                rule_id=zone_rule_id,
                source_file="zone_table.csv",
                source_record=f"Prefix {origin_prefix} -> {dest_prefix} = Zone {zone}",
                detail=f"Origin {norm['origin_postal_code']} ({origin_prefix}) to Destination {norm['destination_postal_code']} ({dest_prefix}) maps to Zone {zone}.",
            )
        ]

        # Package-Level Dimensional & Billable Weight Calculation
        divisor = float(tariff["dimensional_divisor"])
        rounding_rule = tariff["rounding_rule"]
        computed_packages: List[NormalizedPackage] = []
        total_actual = 0.0
        total_dim = 0.0
        total_billable = 0

        for p in norm["packages"]:
            qty = int(p["quantity"])
            dim_raw = (p["length_in"] * p["width_in"] * p["height_in"]) / divisor
            dim_rounded = money_round(dim_raw)
            single_billable = self._apply_rounding(max(p["actual_weight_lb"], dim_raw), rounding_rule)
            pkg_billable = single_billable * qty

            total_actual += p["actual_weight_lb"] * qty
            total_dim += dim_raw * qty
            total_billable += pkg_billable

            computed_packages.append(
                NormalizedPackage(
                    package_id=p["package_id"],
                    quantity=qty,
                    length_in=p["length_in"],
                    width_in=p["width_in"],
                    height_in=p["height_in"],
                    actual_weight_lb=p["actual_weight_lb"],
                    dimensional_weight_lb=dim_rounded,
                    package_billable_weight_lb=pkg_billable,
                    unit_converted=p["unit_converted"],
                )
            )

        # Weight-Break Selection (continuous gap-safe matching for real-time evaluation data)
        sorted_breaks = sorted(tariff["weight_breaks"], key=lambda wb: float(wb["weight_to_lb"]))
        selected_wb: Optional[Dict[str, Any]] = None
        prev_upper = 0.0
        for wb in sorted_breaks:
            w_from = float(wb["weight_from_lb"])
            w_to = float(wb["weight_to_lb"])
            if (w_from <= total_billable <= w_to) or (prev_upper < total_billable <= w_to):
                selected_wb = wb
                break
            prev_upper = w_to

        if selected_wb is None:
            max_supported = sorted_breaks[-1]["weight_to_lb"] if sorted_breaks else 0
            exceptions.append(
                self._make_exception(
                    "WEIGHT_BREAK_EXCEEDED",
                    f"Shipment billable weight ({total_billable} lb) exceeds maximum tariff weight break ({max_supported} lb).",
                    field_name="billable_weight_lb",
                    value=total_billable,
                    hint="Escalate to LTL / Heavy Freight rating desk.",
                )
            )
            return DeterministicRatingOutcome(
                status=QuoteStatus.HUMAN_REVIEW_REQUIRED,
                requires_human_review=True,
                exceptions=exceptions,
                normalized_shipment=norm,
            )

        wb_label = f"{float(selected_wb['weight_from_lb']):.2f}-{float(selected_wb['weight_to_lb']):.2f}"
        wb_rule_id = selected_wb["rule_id"]
        zone_rates = selected_wb["zone_rates"]
        if str(zone) not in zone_rates:
            exceptions.append(
                self._make_exception(
                    "ZONE_RATE_MISSING",
                    f"Tariff {tariff['tariff_id']} weight break {wb_label} has no rate configured for Zone {zone}.",
                    field_name="zone",
                    value=zone,
                )
            )
            return DeterministicRatingOutcome(
                status=QuoteStatus.HUMAN_REVIEW_REQUIRED,
                requires_human_review=True,
                exceptions=exceptions,
                normalized_shipment=norm,
            )

        # Authoritative Pricing Sequence:
        # 1. Base Rate -> 2. Discount -> 3. Minimum Charge Floor -> 4. Fuel Surcharge -> 5. Accessorials -> 6. Total
        base_rate = money_round(float(zone_rates[str(zone)]))
        discount_pct = float(tariff["discount_percentage"])
        discounted_base = money_round(base_rate * (1.0 - discount_pct / 100.0))
        minimum_charge = money_round(float(tariff["minimum_charge"]))
        minimum_charge_applied = discounted_base < minimum_charge
        adjusted_base = money_round(max(discounted_base, minimum_charge))

        charges: List[ChargeLine] = [
            ChargeLine(
                code="BASE",
                type="BASE",
                description=(
                    f"{norm['service_level'].title()} Zone {zone} ({wb_label} lb) — "
                    f"Base ${base_rate:.2f} less {discount_pct:.1f}% discount"
                    + (f", raised to ${minimum_charge:.2f} minimum charge" if minimum_charge_applied else "")
                ),
                amount=adjusted_base,
                rule_id=wb_rule_id,
                tariff_id=tariff["tariff_id"],
                tariff_version=tariff["version"],
                formula_detail=(
                    f"max(${base_rate:.2f} * (1 - {discount_pct}%), ${minimum_charge:.2f}) = "
                    f"max(${discounted_base:.2f}, ${minimum_charge:.2f}) = ${adjusted_base:.2f}"
                ),
            )
        ]

        evidence.append(
            EvidenceCitation(
                category="TARIFF",
                rule_id=wb_rule_id,
                source_file="tariffs.json",
                source_record=f"{tariff['tariff_id']} / {norm['service_level']} / Zone {zone} / {wb_label} lb",
                tariff_version=tariff["version"],
                effective_date=f"{tariff['effective_from']} to {tariff['effective_to']}",
                detail=(
                    f"Base rate ${base_rate:.2f}, Customer discount {discount_pct}%, "
                    f"Minimum charge ${minimum_charge:.2f} -> Adjusted Base ${adjusted_base:.2f}."
                ),
            )
        )

        # Fuel Surcharge
        fuel_info = self.repo.get_active_fuel_index()
        fuel_pct = float(fuel_info["fuel_percentage"]) if tariff.get("fuel_applicable", True) else 0.0
        fuel_charge = money_round(adjusted_base * (fuel_pct / 100.0))
        if fuel_charge > 0:
            charges.append(
                ChargeLine(
                    code="FUEL",
                    type="FUEL",
                    description=f"Fuel surcharge at {fuel_pct}%",
                    amount=fuel_charge,
                    rule_id=fuel_info["rule_id"],
                    tariff_id=tariff["tariff_id"],
                    tariff_version=tariff["version"],
                    formula_detail=f"${adjusted_base:.2f} * {fuel_pct}% = ${fuel_charge:.2f}",
                )
            )
            evidence.append(
                EvidenceCitation(
                    category="FUEL",
                    rule_id=fuel_info["rule_id"],
                    source_file="fuel_index.json",
                    source_record=f"{fuel_info['fuel_index_id']} ({fuel_info['effective_date']})",
                    effective_date=fuel_info["effective_date"],
                    detail=f"Applied {fuel_pct}% fuel index to adjusted base ${adjusted_base:.2f} = ${fuel_charge:.2f}.",
                )
            )

        # Accessorial Rules Evaluation
        acc_rules = self.repo.get_accessorial_rules()
        residential_charge = 0.0
        oversize_charge = 0.0
        requires_specialist_review = False

        max_pkg_length = max(p.length_in for p in computed_packages)

        for rule in acc_rules:
            code = rule["accessorial_code"].upper()
            elig = rule.get("eligibility", {})
            field_name = elig.get("field")
            operator = elig.get("operator")
            threshold_val = elig.get("value")

            matched = False
            if code == "RESIDENTIAL" or field_name == "residential_delivery":
                matched = bool(norm["residential_delivery"]) is bool(threshold_val)
            elif code == "OVERSIZE" or field_name == "length_in":
                limit_val = float(threshold_val or 30)
                if operator == "greater_than":
                    matched = max_pkg_length > limit_val or bool(norm["oversize_handling"])
                else:
                    matched = bool(norm["oversize_handling"])

            if matched:
                amt = money_round(float(rule["amount"]))
                if code == "RESIDENTIAL":
                    residential_charge += amt
                elif code == "OVERSIZE":
                    oversize_charge += amt

                if rule.get("requires_human_review"):
                    requires_specialist_review = True
                    exceptions.append(
                        self._make_exception(
                            "OVERSIZE_REVIEW",
                            f"Oversize handling triggered (max length {max_pkg_length} in / oversize indicator). Specialist approval required.",
                            field_name="length_in",
                            value=max_pkg_length,
                            severity="MEDIUM",
                            hint="Verify physical dimensions and approve or waive oversize accessorial.",
                        )
                    )

                charges.append(
                    ChargeLine(
                        code=code,
                        type="ACCESSORIAL",
                        description=rule["description"],
                        amount=amt,
                        rule_id=rule["rule_id"],
                        tariff_id=tariff["tariff_id"],
                        tariff_version=tariff["version"],
                        formula_detail=f"Eligible {code} accessorial flat charge = ${amt:.2f}",
                    )
                )
                evidence.append(
                    EvidenceCitation(
                        category="ACCESSORIAL",
                        rule_id=rule["rule_id"],
                        source_file="accessorial_rules.json",
                        source_record=f"{code} ({rule['rule_id']})",
                        detail=f"{rule['description']} applied: ${amt:.2f}.",
                    )
                )

        accessorial_total = money_round(residential_charge + oversize_charge)
        total_amount = money_round(adjusted_base + fuel_charge + accessorial_total)

        # Governance Anomaly Threshold Check
        if total_amount > self.settings.anomaly_total_charge_threshold:
            requires_specialist_review = True
            exceptions.append(
                self._make_exception(
                    "HIGH_VALUE_ANOMALY",
                    f"Calculated quote (${total_amount:.2f}) exceeds governance threshold (${self.settings.anomaly_total_charge_threshold:.2f}).",
                    field_name="total_amount",
                    value=total_amount,
                    severity="MEDIUM",
                )
            )

        breakdown = CalculationBreakdown(
            zone=zone,
            zone_rule_id=zone_rule_id,
            tariff_id=tariff["tariff_id"],
            tariff_version=tariff["version"],
            dimensional_divisor=divisor,
            rounding_rule=rounding_rule,
            packages=computed_packages,
            total_actual_weight_lb=money_round(total_actual),
            total_dimensional_weight_lb=money_round(total_dim),
            billable_weight_lb=total_billable,
            weight_break=wb_label,
            weight_break_rule_id=wb_rule_id,
            base_rate=base_rate,
            discount_percentage=discount_pct,
            discounted_base=discounted_base,
            minimum_charge=minimum_charge,
            minimum_charge_applied=minimum_charge_applied,
            adjusted_base=adjusted_base,
            fuel_index_id=fuel_info["fuel_index_id"],
            fuel_percentage=fuel_pct,
            fuel_charge=fuel_charge,
            residential_charge=residential_charge,
            oversize_charge=oversize_charge,
            accessorial_total=accessorial_total,
            total_amount=total_amount,
            currency=tariff.get("currency", "USD"),
        )

        return DeterministicRatingOutcome(
            status=QuoteStatus.PENDING_APPROVAL,
            requires_human_review=requires_specialist_review,
            breakdown=breakdown,
            charges=charges,
            evidence=evidence,
            exceptions=exceptions,
            normalized_shipment=norm,
        )
