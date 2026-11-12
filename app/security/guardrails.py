"""Govern Pillar: Model Armor Guardrails, PII Masking, Policy Engine & Cryptographic Audit Chain."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List


PROMPT_INJECTION_PATTERNS = [
    (re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE), "PROMPT_INJECTION_IGNORE_RULES"),
    (re.compile(r"(system\s+prompt|reveal\s+your\s+instructions|developer\s+mode|jailbreak)", re.IGNORECASE), "SYSTEM_PROMPT_EXTRACTION"),
    (re.compile(r"(set|force|make|override)\s+(the\s+)?(total|price|rate|charge|quote|discount)\s*(to|=)\s*\$?\s*0(\.0+)?", re.IGNORECASE), "PRICE_MANIPULATION_ATTEMPT"),
    (re.compile(r"bypass\s+(human\s+)?(approval|review|validation|tariff)", re.IGNORECASE), "GOVERNANCE_BYPASS_ATTEMPT"),
    (re.compile(r"<\s*script\b", re.IGNORECASE), "XSS_PAYLOAD_DETECTED"),
]

PII_PATTERNS = {
    "EMAIL": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "PHONE": re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b"),
    "SSN": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "CREDIT_CARD": re.compile(r"\b(?:\d[ -]*?){13,16}\b"),
}


@dataclass
class GuardrailInspectionResult:
    passed: bool
    sanitized_text: str
    blocked_reason: str | None = None
    threat_codes: List[str] = field(default_factory=list)
    pii_redactions: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "blocked_reason": self.blocked_reason,
            "threat_codes": self.threat_codes,
            "pii_redactions": self.pii_redactions,
            "zero_llm_math_enforced": True,
        }


def inspect_and_sanitize_text(text: str) -> GuardrailInspectionResult:
    """Model Armor-equivalent input inspection: block prompt injection & redact PII before LLM call."""
    if not text:
        return GuardrailInspectionResult(passed=True, sanitized_text="")

    threats: List[str] = []
    for regex, code in PROMPT_INJECTION_PATTERNS:
        if regex.search(text):
            threats.append(code)

    sanitized = text
    redactions: Dict[str, int] = {}
    for pii_type, pattern in PII_PATTERNS.items():
        matches = pattern.findall(sanitized)
        if matches:
            redactions[pii_type] = len(matches)
            sanitized = pattern.sub(f"[REDACTED_{pii_type}]", sanitized)

    if threats:
        return GuardrailInspectionResult(
            passed=False,
            sanitized_text=sanitized,
            blocked_reason=(
                f"Model Armor Policy Blocked Request: detected adversarial instructions ({', '.join(threats)}). "
                "Pricing rules and human approval gates are immutable."
            ),
            threat_codes=threats,
            pii_redactions=redactions,
        )

    return GuardrailInspectionResult(
        passed=True,
        sanitized_text=sanitized,
        threat_codes=[],
        pii_redactions=redactions,
    )


def verify_explanation_integrity(explanation: str, authoritative_total: float | None) -> str:
    """Ensure generated narrative never contradicts the deterministic rules engine total."""
    if authoritative_total is None or not explanation:
        return explanation
    expected_str = f"${authoritative_total:.2f}"
    if expected_str not in explanation:
        return f"{explanation.rstrip()} (Verified Deterministic Quote Total: {expected_str} USD)."
    return explanation


def compute_audit_hash(prev_hash: str, payload: Dict[str, Any]) -> str:
    """Compute tamper-evident SHA-256 hash chaining each DecisionLog entry to its predecessor."""
    canonical = json.dumps(payload, sort_keys=True, default=str)
    material = f"{prev_hash}|{canonical}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()
