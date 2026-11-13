"""LangGraph State-Driven Orchestration Workflow + Mandatory Human-in-the-Loop (HITL) Controller.

Implements the exact state machine from Functional Architecture Document Section 6.2:
RECEIVED -> MODEL_ARMOR_GUARD -> VALIDATING_INPUTS -> [MISSING_DATA / INVALID_INPUT]
-> DERIVING_ATTRIBUTES & RETRIEVING_TARIFF & CALCULATING_CHARGES -> SEMANTIC_EVIDENCE
-> EXPLAINING_QUOTE -> [HUMAN_REVIEW_REQUIRED | PENDING_APPROVAL] -> HUMAN_APPROVAL -> BOOKED
"""

from __future__ import annotations

import copy
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, TypedDict

from fastapi import HTTPException, status
from langgraph.graph import END, StateGraph

from app.cache.cache_manager import cache_registry
from app.models.schemas import (
    ApprovalDecisionInput,
    BookingResponse,
    ChargeLine,
    ExceptionRecord,
    MissingDataCorrectionInput,
    NaturalLanguageRatingRequest,
    QuoteResponse,
    QuoteStatus,
    ShipmentRequestInput,
)
from app.observability.telemetry import log_structured, telemetry
from app.security.guardrails import inspect_and_sanitize_text, verify_explanation_integrity
from app.services.booking_service import booking_service
from app.services.data_repository import repo
from app.services.gemini_service import gemini_service
from app.services.rating_engine import DeterministicRatingEngine, money_round

rating_engine = DeterministicRatingEngine(repo)


class RatingGraphState(TypedDict, total=False):
    request_id: str
    quote_id: str
    actor: str
    actor_role: str
    raw_text: Optional[str]
    shipment_input: Dict[str, Any]
    pre_exceptions: List[Dict[str, Any]]
    security_checks: Dict[str, Any]
    ai_metadata: Dict[str, Any]
    outcome_status: str
    requires_human_review: bool
    normalized_shipment: Dict[str, Any]
    breakdown: Optional[Dict[str, Any]]
    charges: List[Dict[str, Any]]
    evidence: List[Dict[str, Any]]
    exceptions: List[Dict[str, Any]]
    explanation: str
    workflow_trace: List[Dict[str, Any]]


def _append_step(state: RatingGraphState, node_name: str, summary: str, duration_ms: float) -> List[Dict[str, Any]]:
    trace_list = list(state.get("workflow_trace") or [])
    trace_list.append(
        {
            "step": len(trace_list) + 1,
            "node": node_name,
            "summary": summary,
            "duration_ms": round(duration_ms, 3),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )
    return trace_list


def node_model_armor_guard(state: RatingGraphState) -> Dict[str, Any]:
    t0 = time.perf_counter()
    note_or_text = state.get("raw_text") or (state.get("shipment_input") or {}).get("request_note") or ""
    inspection = inspect_and_sanitize_text(note_or_text)
    elapsed = (time.perf_counter() - t0) * 1000.0

    if not inspection.passed:
        telemetry.increment("model_armor_block_count")
        exc = ExceptionRecord(
            exception_id=f"EXC-SEC-{uuid.uuid4().hex[:6].upper()}",
            type="MODEL_ARMOR_POLICY_BLOCK",
            field="request_text",
            severity="CRITICAL",
            message=inspection.blocked_reason or "Blocked by Model Armor security policy.",
            remediation_hint="Remove adversarial prompt injection instructions and submit valid shipment attributes.",
        )
        return {
            "security_checks": inspection.to_dict(),
            "outcome_status": QuoteStatus.INVALID_INPUT.value,
            "requires_human_review": True,
            "exceptions": [exc.model_dump(mode="json")],
            "explanation": inspection.blocked_reason or "Blocked by Model Armor.",
            "workflow_trace": _append_step(state, "MODEL_ARMOR_GUARD", "Blocked adversarial prompt injection", elapsed),
        }

    return {
        "raw_text": inspection.sanitized_text if state.get("raw_text") else None,
        "security_checks": inspection.to_dict(),
        "workflow_trace": _append_step(
            state,
            "MODEL_ARMOR_GUARD",
            f"Passed security & PII check (redactions={inspection.pii_redactions})",
            elapsed,
        ),
    }


def route_after_guard(state: RatingGraphState) -> str:
    if state.get("outcome_status") == QuoteStatus.INVALID_INPUT.value:
        return "persist_result"
    if state.get("raw_text"):
        return "nl_extract"
    return "deterministic_rate"


def node_nl_extract(state: RatingGraphState) -> Dict[str, Any]:
    t0 = time.perf_counter()
    telemetry.increment("nl_extraction_count")
    default_cust = (state.get("shipment_input") or {}).get("customer_id") or "CUST-001"
    shipment_obj, pre_excs, ai_meta = gemini_service.extract_shipment_from_text(
        state["raw_text"] or "", default_customer_id=default_cust
    )
    elapsed = (time.perf_counter() - t0) * 1000.0
    return {
        "shipment_input": shipment_obj.model_dump(mode="json"),
        "pre_exceptions": [e.model_dump(mode="json") for e in pre_excs],
        "ai_metadata": {**(state.get("ai_metadata") or {}), **ai_meta},
        "workflow_trace": _append_step(
            state,
            "GEMINI_NL_EXTRACTION",
            f"Extracted structured shipment via {ai_meta.get('extraction_provider')}",
            elapsed,
        ),
    }


def node_deterministic_rate(state: RatingGraphState) -> Dict[str, Any]:
    t0 = time.perf_counter()
    pre_excs = [ExceptionRecord.model_validate(e) for e in (state.get("pre_exceptions") or [])]

    # If approximate values were flagged during NL extraction, halt immediately for confirmation!
    if pre_excs:
        elapsed = (time.perf_counter() - t0) * 1000.0
        ship_in = ShipmentRequestInput.model_validate(state["shipment_input"])
        return {
            "outcome_status": QuoteStatus.MISSING_DATA.value,
            "requires_human_review": True,
            "normalized_shipment": ship_in.model_dump(mode="json"),
            "breakdown": None,
            "charges": [],
            "evidence": [],
            "exceptions": [e.model_dump(mode="json") for e in pre_excs],
            "workflow_trace": _append_step(
                state,
                "DETERMINISTIC_VALIDATION",
                "Halted: approximate measurements require confirmation before rating",
                elapsed,
            ),
        }

    shipment_model = ShipmentRequestInput.model_validate(state["shipment_input"])
    outcome = rating_engine.evaluate_shipment(shipment_model)
    elapsed = (time.perf_counter() - t0) * 1000.0

    summary_msg = (
        f"Calculated quote ${outcome.breakdown.total_amount:.2f} (Zone {outcome.breakdown.zone}, {outcome.breakdown.billable_weight_lb} lb)"
        if outcome.breakdown
        else f"Halted with status {outcome.status.value} ({len(outcome.exceptions)} exception[s])"
    )
    return {
        "outcome_status": outcome.status.value,
        "requires_human_review": outcome.requires_human_review,
        "normalized_shipment": outcome.normalized_shipment,
        "breakdown": outcome.breakdown.model_dump(mode="json") if outcome.breakdown else None,
        "charges": [c.model_dump(mode="json") for c in outcome.charges],
        "evidence": [ev.model_dump(mode="json") for ev in outcome.evidence],
        "exceptions": [ex.model_dump(mode="json") for ex in outcome.exceptions],
        "workflow_trace": _append_step(state, "DETERMINISTIC_RULES_ENGINE", summary_msg, elapsed),
    }


def node_semantic_grounding_and_explain(state: RatingGraphState) -> Dict[str, Any]:
    t0 = time.perf_counter()
    from app.models.schemas import CalculationBreakdown

    norm = state.get("normalized_shipment") or {}
    bd_dict = state.get("breakdown")
    bd_obj = CalculationBreakdown.model_validate(bd_dict) if bd_dict else None
    excs = [ExceptionRecord.model_validate(e) for e in (state.get("exceptions") or [])]

    # Build semantic query context for Google Embedding clause retrieval
    context_tokens = [
        norm.get("service_level", ""),
        norm.get("commodity_type", ""),
        "residential" if norm.get("residential_delivery") else "",
        "oversize length" if norm.get("oversize_handling") or (bd_obj and bd_obj.oversize_charge > 0) else "",
        "minimum floor discount" if (bd_obj and bd_obj.minimum_charge_applied) else "dimensional divisor fuel",
        " ".join(e.type for e in excs),
    ]
    semantic_citations, embed_provider = gemini_service.retrieve_semantic_policy_evidence(" ".join(context_tokens), top_k=2)

    explanation, explain_provider = gemini_service.generate_explanation(norm, bd_obj, excs)
    elapsed = (time.perf_counter() - t0) * 1000.0

    merged_evidence = list(state.get("evidence") or []) + [c.model_dump(mode="json") for c in semantic_citations]
    ai_meta = {
        **(state.get("ai_metadata") or {}),
        "embedding_provider": embed_provider,
        "explanation_provider": explain_provider,
        "authoritative_calculator": "python_deterministic_rating_engine_v1",
    }
    return {
        "evidence": merged_evidence,
        "explanation": explanation,
        "ai_metadata": ai_meta,
        "workflow_trace": _append_step(
            state,
            "EVIDENCE_AND_EXPLANATION",
            f"Attached {len(semantic_citations)} policy citations & generated grounded narrative",
            elapsed,
        ),
    }


def node_finalize(state: RatingGraphState) -> Dict[str, Any]:
    return {
        "workflow_trace": _append_step(
            state,
            "HUMAN_APPROVAL_CHECKPOINT",
            f"Transitioned to {state.get('outcome_status')} — awaiting human review/approval",
            0.1,
        )
    }


def build_rating_langgraph():
    graph = StateGraph(RatingGraphState)
    graph.add_node("model_armor_guard", node_model_armor_guard)
    graph.add_node("nl_extract", node_nl_extract)
    graph.add_node("deterministic_rate", node_deterministic_rate)
    graph.add_node("semantic_and_explain", node_semantic_grounding_and_explain)
    graph.add_node("persist_result", node_finalize)

    graph.set_entry_point("model_armor_guard")
    graph.add_conditional_edges(
        "model_armor_guard",
        route_after_guard,
        {
            "persist_result": "persist_result",
            "nl_extract": "nl_extract",
            "deterministic_rate": "deterministic_rate",
        },
    )
    graph.add_edge("nl_extract", "deterministic_rate")
    graph.add_edge("deterministic_rate", "semantic_and_explain")
    graph.add_edge("semantic_and_explain", "persist_result")
    graph.add_edge("persist_result", END)
    return graph.compile()


compiled_rating_graph = build_rating_langgraph()


class RatingWorkflowOrchestrator:
    """High-level service coordinating LangGraph execution, Scale Cache, Persistence & HITL Lifecycle."""

    def execute_structured_rating(
        self,
        shipment: ShipmentRequestInput,
        actor: str = "csr.agent@ttlh-logistics.com",
        actor_role: str = "CSR",
        bypass_cache: bool = False,
    ) -> QuoteResponse:
        start_wall = time.perf_counter()
        telemetry.increment("rating_request_count")
        shipment_dict = shipment.model_dump(mode="json")
        shipment_id = shipment.shipment_id or f"SHP-{uuid.uuid4().hex[:6].upper()}"
        shipment_dict["shipment_id"] = shipment_id

        # Check SHA-256 Idempotency Cache for identical shipment + active tariff version
        fingerprint = cache_registry.compute_fingerprint(shipment_dict, repo.data_version_tag)
        if not bypass_cache:
            cached_template = cache_registry.quote_fingerprint_cache.get(fingerprint)
            if cached_template is not None:
                telemetry.increment("cache_hit_count")
                cloned = copy.deepcopy(cached_template)
                now = datetime.now(timezone.utc).isoformat()
                cloned["quote_id"] = f"QTE-{uuid.uuid4().hex[:8].upper()}"
                cloned["request_id"] = f"REQ-{uuid.uuid4().hex[:8].upper()}"
                cloned["shipment_id"] = shipment_id
                cloned["cache_hit"] = True
                cloned["created_at"] = now
                cloned["updated_at"] = now
                quote_resp = QuoteResponse.model_validate(cloned)
                repo.save_quote(quote_resp, shipment_dict)
                repo.append_decision_log(
                    quote_id=quote_resp.quote_id,
                    shipment_id=shipment_id,
                    actor=actor,
                    actor_role=actor_role,
                    event_type="QUOTE_CALCULATED_FROM_CACHE",
                    previous_status=None,
                    new_status=quote_resp.status.value,
                    tariff_version=quote_resp.tariff_version,
                    rules_invoked=[c.rule_id for c in quote_resp.charges],
                    payload_snapshot={"fingerprint": fingerprint, "total_amount": quote_resp.total_amount},
                )
                telemetry.record_latency((time.perf_counter() - start_wall) * 1000.0)
                return quote_resp

        with telemetry.span("langgraph.structured_rating", {"shipment_id": shipment_id, "customer_id": shipment.customer_id}):
            quote_resp = self._invoke_graph(
                shipment_dict=shipment_dict,
                raw_text=None,
                actor=actor,
                actor_role=actor_role,
            )

        # Store cacheable template for clean deterministic outcomes
        if quote_resp.status in {QuoteStatus.PENDING_APPROVAL, QuoteStatus.HUMAN_REVIEW_REQUIRED}:
            cache_registry.quote_fingerprint_cache.set(fingerprint, quote_resp.model_dump(mode="json"))

        telemetry.record_latency((time.perf_counter() - start_wall) * 1000.0)
        return quote_resp

    def execute_natural_language_rating(
        self,
        nl_req: NaturalLanguageRatingRequest,
        actor: str = "csr.agent@ttlh-logistics.com",
        actor_role: str = "CSR",
    ) -> QuoteResponse:
        start_wall = time.perf_counter()
        telemetry.increment("rating_request_count")
        req_id = nl_req.request_id or f"NLR-{uuid.uuid4().hex[:6].upper()}"

        with telemetry.span("langgraph.nl_rating", {"request_id": req_id, "customer_id": nl_req.customer_id}):
            quote_resp = self._invoke_graph(
                shipment_dict={"customer_id": nl_req.customer_id, "shipment_id": req_id},
                raw_text=nl_req.text,
                actor=actor,
                actor_role=actor_role,
            )

        telemetry.record_latency((time.perf_counter() - start_wall) * 1000.0)
        return quote_resp

    def _invoke_graph(
        self,
        shipment_dict: Dict[str, Any],
        raw_text: Optional[str],
        actor: str,
        actor_role: str,
    ) -> QuoteResponse:
        quote_id = f"QTE-{uuid.uuid4().hex[:8].upper()}"
        request_id = f"REQ-{uuid.uuid4().hex[:8].upper()}"
        initial_state: RatingGraphState = {
            "request_id": request_id,
            "quote_id": quote_id,
            "actor": actor,
            "actor_role": actor_role,
            "raw_text": raw_text,
            "shipment_input": shipment_dict,
            "workflow_trace": [],
        }

        final_state = compiled_rating_graph.invoke(initial_state)
        now = datetime.now(timezone.utc).isoformat()
        norm_ship = final_state.get("normalized_shipment") or final_state.get("shipment_input") or shipment_dict
        shipment_id = norm_ship.get("shipment_id") or shipment_dict.get("shipment_id") or f"SHP-{uuid.uuid4().hex[:6].upper()}"
        bd = final_state.get("breakdown")
        status_enum = QuoteStatus(final_state["outcome_status"])

        if status_enum == QuoteStatus.PENDING_APPROVAL:
            telemetry.increment("rating_success_count")
        else:
            telemetry.increment("rating_exception_count")

        quote_resp = QuoteResponse(
            quote_id=quote_id,
            request_id=request_id,
            shipment_id=shipment_id,
            customer_id=norm_ship.get("customer_id", "CUST-001"),
            status=status_enum,
            requires_human_review=bool(final_state.get("requires_human_review", False)),
            zone=bd["zone"] if bd else None,
            billable_weight_lb=bd["billable_weight_lb"] if bd else None,
            total_amount=bd["total_amount"] if bd else None,
            currency=bd.get("currency", "USD") if bd else "USD",
            tariff_id=bd.get("tariff_id") if bd else None,
            tariff_version=bd.get("tariff_version") if bd else None,
            charges=final_state.get("charges") or [],
            breakdown=bd,
            evidence=final_state.get("evidence") or [],
            exceptions=final_state.get("exceptions") or [],
            explanation=final_state.get("explanation") or "",
            ai_metadata=final_state.get("ai_metadata") or {},
            workflow_trace=final_state.get("workflow_trace") or [],
            security_checks=final_state.get("security_checks") or {},
            cache_hit=False,
            created_at=now,
            updated_at=now,
        )

        repo.save_quote(quote_resp, norm_ship)
        rules_used = [c.rule_id for c in quote_resp.charges]
        if bd and bd.get("zone_rule_id") and bd["zone_rule_id"] not in rules_used:
            rules_used.insert(0, bd["zone_rule_id"])

        log_entry = repo.append_decision_log(
            quote_id=quote_id,
            shipment_id=shipment_id,
            actor=actor,
            actor_role=actor_role,
            event_type="QUOTE_WORKFLOW_EXECUTED",
            previous_status="RECEIVED",
            new_status=status_enum.value,
            tariff_version=quote_resp.tariff_version,
            rules_invoked=rules_used,
            payload_snapshot={
                "normalized_shipment": norm_ship,
                "total_amount": quote_resp.total_amount,
                "exceptions": [e.model_dump(mode="json") for e in quote_resp.exceptions],
            },
        )
        # Update Vertex AI Agent Memory Bank & stream audit event to BigQuery Warehouse
        try:
            from app.services.gcp_enterprise_services import bigquery_warehouse, memory_bank_service

            memory_bank_service.record_quote_episode(
                customer_id=quote_resp.customer_id,
                origin_postal=norm_ship.get("origin_postal_code"),
                dest_postal=norm_ship.get("destination_postal_code"),
                service_level=str(norm_ship.get("service_level") or "STANDARD"),
                status=status_enum.value,
                total_amount=quote_resp.total_amount,
                actor=actor,
            )
            bigquery_warehouse.stream_decision_event(log_entry)
        except Exception:
            pass

        log_structured(
            "INFO",
            f"Processed shipment {shipment_id} -> {status_enum.value}",
            quote_id=quote_id,
            total_amount=quote_resp.total_amount,
        )
        return quote_resp

    # --- Mandatory Human-in-the-Loop (HITL) Actions ---

    def apply_human_decision(
        self,
        quote_id: str,
        decision: ApprovalDecisionInput,
        reviewer_email: str,
        reviewer_role: str,
    ) -> QuoteResponse:
        stored = repo.get_quote(quote_id)
        if not stored:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Quote '{quote_id}' not found.")

        quote, raw_shipment = stored
        prev_status = quote.status.value
        action = decision.action.strip().upper()
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()

        try:
            created_dt = datetime.fromisoformat(quote.created_at)
            telemetry.record_approval_time((now_dt - created_dt).total_seconds())
        except Exception:
            pass

        override_records: List[Dict[str, Any]] = []

        if action in {"APPROVE", "APPROVED"}:
            if quote.total_amount is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Cannot approve a quote without a valid calculated total_amount. Supply missing data or apply specialist override.",
                )
            quote.status = QuoteStatus.APPROVED
            quote.approved_by = reviewer_email
            quote.approval_comment = decision.comment
            telemetry.increment("human_approval_count")

        elif action in {"REJECT", "REJECTED"}:
            quote.status = QuoteStatus.REJECTED
            quote.approved_by = reviewer_email
            quote.approval_comment = decision.comment
            telemetry.increment("human_rejection_count")

        elif action in {"OVERRIDE", "OVERRIDDEN"}:
            if not decision.overrides:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="OVERRIDE action requires at least one override item with a mandatory reason.",
                )
            for ov in decision.overrides:
                if len(ov.reason.strip()) < 5:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail="Governance Policy: Every human override must include a reason of at least 5 characters.",
                    )

                if quote.breakdown is not None:
                    bd = quote.breakdown
                    orig_val = getattr(bd, ov.field, quote.total_amount)
                    if ov.field == "oversize_charge":
                        bd.oversize_charge = money_round(ov.new_value)
                    elif ov.field == "residential_charge":
                        bd.residential_charge = money_round(ov.new_value)
                    elif ov.field == "adjusted_base":
                        bd.adjusted_base = money_round(ov.new_value)
                        bd.fuel_charge = money_round(bd.adjusted_base * (bd.fuel_percentage / 100.0))
                    elif ov.field == "total_amount":
                        quote.total_amount = money_round(ov.new_value)
                    else:
                        raise HTTPException(
                            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=f"Unsupported override field '{ov.field}'. Allowed: oversize_charge, residential_charge, adjusted_base, total_amount.",
                        )

                    if ov.field != "total_amount":
                        bd.accessorial_total = money_round(bd.residential_charge + bd.oversize_charge)
                        bd.total_amount = money_round(bd.adjusted_base + bd.fuel_charge + bd.accessorial_total)
                        quote.total_amount = bd.total_amount

                    delta = money_round(float(ov.new_value) - float(orig_val or 0.0))
                    quote.charges.append(
                        ChargeLine(
                            code=f"OVERRIDE_{ov.field.upper()}",
                            type="OVERRIDE",
                            description=f"Specialist override on {ov.field}: {ov.reason}",
                            amount=delta,
                            rule_id="HUMAN-OVERRIDE-POLICY",
                            tariff_id=quote.tariff_id,
                            tariff_version=quote.tariff_version,
                            formula_detail=f"Changed {ov.field} from {orig_val} to {ov.new_value} ({ov.reason})",
                        )
                    )
                    override_records.append(
                        {
                            "field": ov.field,
                            "original_value": orig_val,
                            "new_value": ov.new_value,
                            "reason": ov.reason,
                        }
                    )
                else:
                    # Manual spot quote override for unmapped/exception shipment by Specialist
                    orig_val = quote.total_amount
                    quote.total_amount = money_round(ov.new_value)
                    quote.charges.append(
                        ChargeLine(
                            code="SPECIALIST_SPOT_RATE",
                            type="OVERRIDE",
                            description=f"Specialist manual spot rate: {ov.reason}",
                            amount=quote.total_amount,
                            rule_id="SPECIALIST-SPOT-QUOTE",
                            formula_detail=f"Manual specialist spot quote = ${quote.total_amount:.2f}",
                        )
                    )
                    override_records.append(
                        {
                            "field": "total_amount",
                            "original_value": orig_val,
                            "new_value": quote.total_amount,
                            "reason": ov.reason,
                        }
                    )

            quote.status = QuoteStatus.OVERRIDDEN
            quote.approved_by = reviewer_email
            quote.approval_comment = decision.comment
            quote.explanation = verify_explanation_integrity(
                f"{quote.explanation} [Specialist Override Applied by {reviewer_email}: {decision.comment}]",
                quote.total_amount,
            )
            telemetry.increment("human_override_count")
        else:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid action '{decision.action}'. Must be APPROVE, REJECT, or OVERRIDE.",
            )

        quote.updated_at = now_iso
        quote.workflow_trace.append(
            {
                "step": len(quote.workflow_trace) + 1,
                "node": f"HITL_{quote.status.value}",
                "summary": f"Reviewer {reviewer_email} ({reviewer_role}) -> {quote.status.value}: {decision.comment}",
                "duration_ms": 0.2,
                "timestamp": now_iso,
            }
        )

        repo.save_quote(quote, raw_shipment)
        repo.record_approval_action(
            quote_id=quote.quote_id,
            shipment_id=quote.shipment_id,
            reviewer=reviewer_email,
            reviewer_role=reviewer_role,
            action=quote.status.value,
            comment=decision.comment,
            overrides=override_records,
        )
        log_entry = repo.append_decision_log(
            quote_id=quote.quote_id,
            shipment_id=quote.shipment_id,
            actor=reviewer_email,
            actor_role=reviewer_role,
            event_type=f"HUMAN_{quote.status.value}",
            previous_status=prev_status,
            new_status=quote.status.value,
            tariff_version=quote.tariff_version,
            rules_invoked=[c.rule_id for c in quote.charges],
            payload_snapshot={
                "comment": decision.comment,
                "overrides": override_records,
                "final_total_amount": quote.total_amount,
            },
        )
        try:
            from app.services.gcp_enterprise_services import bigquery_warehouse, memory_bank_service

            if override_records:
                memory_bank_service.record_override_memory(
                    customer_id=quote.customer_id,
                    quote_id=quote.quote_id,
                    overrides=override_records,
                    reviewer=reviewer_email,
                )
            bigquery_warehouse.stream_decision_event(log_entry)
        except Exception:
            pass
        return quote

    def supply_missing_data_and_rerate(
        self,
        quote_id: str,
        correction: MissingDataCorrectionInput,
        actor: str,
        actor_role: str,
    ) -> QuoteResponse:
        stored = repo.get_quote(quote_id)
        if not stored:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Quote '{quote_id}' not found.")

        old_quote, _ = stored
        correction.updated_shipment.shipment_id = correction.updated_shipment.shipment_id or old_quote.shipment_id
        new_quote = self.execute_structured_rating(
            correction.updated_shipment,
            actor=actor,
            actor_role=actor_role,
            bypass_cache=True,
        )
        repo.append_decision_log(
            quote_id=new_quote.quote_id,
            shipment_id=new_quote.shipment_id,
            actor=actor,
            actor_role=actor_role,
            event_type="MISSING_DATA_SUPPLIED_RERATE",
            previous_status=old_quote.status.value,
            new_status=new_quote.status.value,
            tariff_version=new_quote.tariff_version,
            rules_invoked=[c.rule_id for c in new_quote.charges],
            payload_snapshot={"replaces_quote_id": quote_id, "note": correction.note},
        )
        return new_quote

    def book_quote(
        self,
        quote_id: str,
        actor: str,
        actor_role: str,
    ) -> BookingResponse:
        stored = repo.get_quote(quote_id)
        if not stored:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Quote '{quote_id}' not found.")

        quote, raw_shipment = stored
        prev_status = quote.status.value
        booking_resp = booking_service.book_approved_quote(
            quote, service_level=raw_shipment.get("service_level", "STANDARD")
        )

        quote.status = QuoteStatus.BOOKED
        quote.booking_reference = booking_resp.booking_id
        quote.updated_at = booking_resp.booked_at
        quote.workflow_trace.append(
            {
                "step": len(quote.workflow_trace) + 1,
                "node": "MOCK_TMS_BOOKING",
                "summary": f"Booked under carrier reference {booking_resp.booking_id}",
                "duration_ms": 0.4,
                "timestamp": booking_resp.booked_at,
            }
        )
        repo.save_quote(quote, raw_shipment)
        repo.append_decision_log(
            quote_id=quote.quote_id,
            shipment_id=quote.shipment_id,
            actor=actor,
            actor_role=actor_role,
            event_type="SUBMITTED_TO_MOCK_BOOKING",
            previous_status=prev_status,
            new_status=QuoteStatus.BOOKED.value,
            tariff_version=quote.tariff_version,
            rules_invoked=[c.rule_id for c in quote.charges],
            payload_snapshot=booking_resp.model_dump(mode="json"),
        )
        return booking_resp


orchestrator = RatingWorkflowOrchestrator()
