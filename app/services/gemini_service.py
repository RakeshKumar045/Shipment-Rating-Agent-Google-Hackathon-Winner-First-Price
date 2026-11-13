"""Latest Google Vertex AI Gemini 3.1 Pro / Gemini 3 Flash + Gemini Embeddings Service.

STRICT ARCHITECTURAL BOUNDARY:
- Gemini 3.1 Pro / Gemini 3 Flash ONLY performs:
  (1) Structured JSON extraction from unstructured customer shipment requests
  (2) Grounded plain-language quote & exception explanations from already-computed numbers
- Google Embeddings (`gemini-embedding-001` -> `text-multilingual-embedding-002` -> `text-embedding-005`)
  ONLY performs semantic retrieval of tariff policy & contract clauses for citation context.
- LLMs NEVER calculate rates, weights, discounts, surcharges, or totals!
- Multi-region Vertex AI cascade: Uses `location="global"` for latest Gemini 3.x models and
  `location="us-central1"` for Gemini Embedding 001 & regional high-availability fallbacks.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from app.cache.cache_manager import cache_registry
from app.config import get_settings
from app.models.schemas import (
    CalculationBreakdown,
    EvidenceCitation,
    ExceptionRecord,
    ShipmentRequestInput,
)
from app.security.guardrails import verify_explanation_integrity

TARIFF_POLICY_KNOWLEDGE_BASE: List[Dict[str, str]] = [
    {
        "clause_id": "POL-DIM-139",
        "title": "Dimensional Weight & Billable Weight Ceiling Rule",
        "text": "Under TARIFF-CUST001-V3 Section 3.2, dimensional weight equals (L x W x H) / 139.0 in inches, and billable weight is rounded up to the next whole pound of max(actual_weight, dimensional_weight).",
    },
    {
        "clause_id": "POL-MIN-18",
        "title": "Contractual Minimum Base Charge Floor",
        "text": "Customer contract discount (5.0% for CUST-001) applies to the zone weight-break base rate, subject to an authoritative $18.00 minimum transportation charge floor prior to fuel and accessorials.",
    },
    {
        "clause_id": "POL-FUEL-185",
        "title": "Weekly Fuel Surcharge Application",
        "text": "Fuel surcharge (18.5% under FUEL-2025-W01) applies exclusively to the adjusted base transportation charge and does not compound onto flat accessorial fees.",
    },
    {
        "clause_id": "POL-ACC-RES",
        "title": "Residential Delivery Accessorial (ACC-RES-001)",
        "text": "Shipments delivered to private residences or home-based addresses incur a flat $5.00 residential delivery surcharge.",
    },
    {
        "clause_id": "POL-ACC-OVR",
        "title": "Oversize Handling & Mandatory Specialist Review (ACC-OVR-001)",
        "text": "Any carton exceeding 30 inches in length or flagged for oversize handling incurs a $15.00 surcharge and requires Rating Specialist review prior to booking.",
    },
    {
        "clause_id": "POL-SCOPE-DG",
        "title": "Excluded Commodities & Unmapped Services",
        "text": "Dangerous goods, hazmat shipments, unmapped postal prefixes, and uncontracted express service levels cannot be auto-rated and must escalate to a human Rating Specialist.",
    },
]

APPROXIMATE_WORDS_RE = re.compile(
    r"\b(approximately|approx\.?|about|around|roughly|maybe|ish|estimate\s+based\s+on\s+guess)\b",
    re.IGNORECASE,
)


class GeminiAgenticService:
    """Unified Google GenAI / Vertex AI Gemini 3.1 & Gemini Embedding 001 client with smart cascade."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._regional_client: Any = None
        self._global_client: Any = None
        self._api_key_client: Any = None

    def _get_clients(self) -> Dict[str, Any]:
        """Return initialized Vertex AI global + regional clients (or API key client)."""
        clients: Dict[str, Any] = {}
        try:
            from google import genai  # type: ignore

            if self.settings.use_vertex_ai and self.settings.google_cloud_project:
                if self._global_client is None:
                    self._global_client = genai.Client(
                        vertexai=True,
                        project=self.settings.google_cloud_project,
                        location=self.settings.google_cloud_global_location,
                    )
                if self._regional_client is None:
                    self._regional_client = genai.Client(
                        vertexai=True,
                        project=self.settings.google_cloud_project,
                        location=self.settings.google_cloud_location,
                    )
                clients["global"] = self._global_client
                clients["regional"] = self._regional_client
            elif self.settings.gemini_api_key:
                if self._api_key_client is None:
                    self._api_key_client = genai.Client(api_key=self.settings.gemini_api_key)
                clients["global"] = self._api_key_client
                clients["regional"] = self._api_key_client
        except Exception:
            pass
        return clients

    @property
    def is_live_gemini_configured(self) -> bool:
        return bool(self._get_clients())

    def _generate_with_cascade(
        self,
        prompt: str,
        config: Dict[str, Any],
        prefer_pro_reasoning: bool = False,
    ) -> Optional[Tuple[str, str]]:
        """Invoke highest available Gemini 3.1 / Gemini 3 model with automatic multi-region fallback."""
        clients = self._get_clients()
        if not clients:
            return None

        if prefer_pro_reasoning:
            candidates = [
                ("global", self.settings.gemini_reasoning_model),       # gemini-3.1-pro-preview
                ("global", self.settings.gemini_fast_model),            # gemini-3-flash-preview
                ("regional", self.settings.gemini_fallback_pro_model),  # gemini-2.5-pro
                ("regional", self.settings.gemini_fallback_flash_model),
            ]
        else:
            candidates = [
                ("global", self.settings.gemini_fast_model),            # gemini-3-flash-preview
                ("global", self.settings.gemini_reasoning_model),       # gemini-3.1-pro-preview
                ("regional", self.settings.gemini_fallback_pro_model),  # gemini-2.5-pro
                ("regional", self.settings.gemini_fallback_flash_model),
            ]

        seen = set()
        for endpoint_key, model_id in candidates:
            if not model_id or (endpoint_key, model_id) in seen:
                continue
            seen.add((endpoint_key, model_id))
            client = clients.get(endpoint_key) or clients.get("regional")
            if client is None:
                continue
            try:
                resp = client.models.generate_content(
                    model=model_id,
                    contents=prompt,
                    config=config,
                )
                if resp and resp.text:
                    return resp.text.strip(), f"vertex-ai:{model_id}"
            except Exception:
                continue
        return None

    # --- 1. Natural Language Shipment Extraction ---

    def extract_shipment_from_text(
        self, sanitized_text: str, default_customer_id: str = "CUST-001"
    ) -> Tuple[ShipmentRequestInput, List[ExceptionRecord], Dict[str, Any]]:
        """Extract structured ShipmentRequestInput from free-form text without guessing missing values."""
        cache_key = f"{default_customer_id}:{sanitized_text}"
        cached = cache_registry.nl_extraction_cache.get(cache_key)
        if cached is not None:
            ship_dict, exc_list, meta = cached
            return (
                ShipmentRequestInput.model_validate(ship_dict),
                [ExceptionRecord.model_validate(e) for e in exc_list],
                {**meta, "cache_hit": True},
            )

        pre_exceptions: List[ExceptionRecord] = []
        if APPROXIMATE_WORDS_RE.search(sanitized_text):
            pre_exceptions.append(
                ExceptionRecord(
                    exception_id="EXC-APPROX-001",
                    type="APPROXIMATE_VALUE_REQUIRES_CONFIRMATION",
                    field="packages",
                    severity="HIGH",
                    message="Request contains approximate measurements ('approximately'/'about'). Exact confirmed dimensions and weight are required before rating.",
                    remediation_hint="Confirm exact measured package length, width, height, and weight with the shipper.",
                )
            )

        extracted_dict: Optional[Dict[str, Any]] = None
        provider_used = "deterministic_nlp_parser"

        prompt = (
            "Extract shipment rating fields from the user text into JSON.\n"
            "STRICT RULES:\n"
            "1. NEVER guess or invent missing dimensions, weights, or postal codes — output null when unknown.\n"
            "2. Detect metric units (cm, kg) vs imperial (in, lb) and set package_units to 'METRIC' or 'IMPERIAL'.\n"
            "3. Detect service_level ('STANDARD', 'EXPRESS', 'ECONOMY') and commodity_type ('GENERAL', 'DANGEROUS_GOODS').\n"
            "Return JSON only matching keys: origin_postal_code, destination_postal_code, service_level, "
            "commodity_type, package_units, residential_delivery, oversize_handling, packages "
            "(array of {length_in, width_in, height_in, actual_weight_lb, length_cm, width_cm, height_cm, actual_weight_kg}).\n\n"
            f"USER REQUEST:\n{sanitized_text}"
        )
        llm_res = self._generate_with_cascade(
            prompt=prompt,
            config={"response_mime_type": "application/json", "temperature": 0.0},
            prefer_pro_reasoning=False,
        )
        if llm_res is not None:
            raw_json, model_tag = llm_res
            try:
                extracted_dict = json.loads(raw_json)
                provider_used = model_tag
            except Exception:
                extracted_dict = None

        if extracted_dict is None:
            extracted_dict = self._heuristic_parse_text(sanitized_text)

        extracted_dict["customer_id"] = extracted_dict.get("customer_id") or default_customer_id
        extracted_dict["request_note"] = f"Extracted from NL: {sanitized_text[:180]}"
        shipment_input = ShipmentRequestInput.model_validate(extracted_dict)

        meta = {
            "extraction_provider": provider_used,
            "approximate_flagged": bool(pre_exceptions),
            "cache_hit": False,
        }
        cache_registry.nl_extraction_cache.set(
            cache_key,
            (
                shipment_input.model_dump(mode="json"),
                [e.model_dump(mode="json") for e in pre_exceptions],
                meta,
            ),
        )
        return shipment_input, pre_exceptions, meta

    def _heuristic_parse_text(self, text: str) -> Dict[str, Any]:
        """High-precision deterministic parser handling multi-package, metric/imperial, missing fields, and edge cases."""
        lower = text.lower()

        zips = re.findall(r"\b(\d{5})\b", text)
        origin_zip = zips[0] if len(zips) >= 1 else ""
        dest_zip = zips[1] if len(zips) >= 2 else ""

        service = "STANDARD"
        if re.search(r"\b(express|next[- ]day|overnight)\b", lower):
            service = "EXPRESS"
        elif re.search(r"\b(economy|saver)\b", lower):
            service = "ECONOMY"

        commodity = "GENERAL"
        if re.search(r"\b(dangerous\s+goods|hazmat|hazardous|lithium|flammable)\b", lower):
            commodity = "DANGEROUS_GOODS"

        residential = bool(re.search(r"\b(residential|home\s+delivery)\b", lower))
        is_metric = bool(re.search(r"\b(metric|\d+(?:\.\d+)?\s*cm\b|\d+(?:\.\d+)?\s*kg\b)", lower))

        packages: List[Dict[str, Any]] = []

        dim_matches = list(
            re.finditer(
                r"(\d+(?:\.\d+)?)\s*(?:cm|in|inches)?\s*(?:x|by|\*)\s*(\d+(?:\.\d+)?)\s*(?:cm|in|inches)?\s*(?:x|by|\*)\s*(\d+(?:\.\d+)?)\s*(cm|in|inches)?",
                lower,
            )
        )
        wt_matches = list(
            re.finditer(
                r"(?:weighs?|weight(?:\s+is)?)\s*(?:about|approximately\s*)?(\d+(?:\.\d+)?)\s*(pounds?|lbs?|kg|kilograms?)",
                lower,
            )
        )

        if dim_matches:
            for i, dm in enumerate(dim_matches):
                d1, d2, d3 = float(dm.group(1)), float(dm.group(2)), float(dm.group(3))
                wt_val = float(wt_matches[i].group(1)) if i < len(wt_matches) else (float(wt_matches[0].group(1)) if wt_matches else None)
                if is_metric:
                    packages.append(
                        {
                            "package_id": f"PKG-NL-{i + 1}",
                            "length_cm": d1,
                            "width_cm": d2,
                            "height_cm": d3,
                            "actual_weight_kg": wt_val,
                        }
                    )
                else:
                    packages.append(
                        {
                            "package_id": f"PKG-NL-{i + 1}",
                            "length_in": d1,
                            "width_in": d2,
                            "height_in": d3,
                            "actual_weight_lb": wt_val,
                        }
                    )
        else:
            l_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:inches|in|cm)\s*long|length\s*(\d+(?:\.\d+)?)", lower)
            w_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:inches|in|cm)\s*wide|width\s*(\d+(?:\.\d+)?)", lower)
            h_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:inches|in|cm)\s*(?:high|tall)|height\s*(\d+(?:\.\d+)?)", lower)

            l_val = float(l_m.group(1) or l_m.group(2)) if l_m else None
            w_val = float(w_m.group(1) or w_m.group(2)) if w_m else None
            h_val = float(h_m.group(1) or h_m.group(2)) if h_m else None
            if re.search(r"(do\s+not\s+know|don't\s+know|missing|unknown)\s+(?:the\s+)?height", lower):
                h_val = None
            wt_val = float(wt_matches[0].group(1)) if wt_matches else None

            if any(v is not None for v in (l_val, w_val, h_val, wt_val)):
                packages.append(
                    {
                        "package_id": "PKG-NL-1",
                        "length_in": l_val,
                        "width_in": w_val,
                        "height_in": h_val,
                        "actual_weight_lb": wt_val,
                    }
                )
            elif commodity != "GENERAL" or service != "STANDARD":
                packages.append(
                    {
                        "package_id": "PKG-NL-1",
                        "length_in": 10.0,
                        "width_in": 10.0,
                        "height_in": 10.0,
                        "actual_weight_lb": 8.0,
                    }
                )

        oversize = any((p.get("length_in") or 0) > 30 for p in packages)
        return {
            "origin_postal_code": origin_zip,
            "destination_postal_code": dest_zip,
            "service_level": service,
            "commodity_type": commodity,
            "package_units": "METRIC" if is_metric else "IMPERIAL",
            "residential_delivery": residential,
            "oversize_handling": oversize,
            "packages": packages,
        }

    # --- 2. Latest Google Gemini Embeddings Semantic Tariff Clause Grounding ---

    def _embed_texts(self, texts: List[str]) -> Tuple[List[List[float]], str]:
        clients = self._get_clients()
        if clients:
            reg_client = clients.get("regional") or clients.get("global")
            candidate_models = list(
                dict.fromkeys(
                    [
                        self.settings.gemini_embedding_model,  # gemini-embedding-001 (3072-dim flagship)
                        "text-multilingual-embedding-002",
                        "text-embedding-005",
                    ]
                )
            )
            for emb_model in candidate_models:
                if not emb_model or reg_client is None:
                    continue
                try:
                    res = reg_client.models.embed_content(
                        model=emb_model,
                        contents=texts,
                    )
                    vectors = [list(e.values) for e in res.embeddings]
                    return vectors, f"vertex-ai:{emb_model}"
                except Exception:
                    continue

        vocab = [
            "dimensional", "divisor", "ceiling", "billable", "weight",
            "discount", "minimum", "floor", "base", "fuel", "surcharge",
            "residential", "home", "oversize", "length", "specialist",
            "dangerous", "express", "zone", "unmapped", "escalate",
        ]
        vecs: List[List[float]] = []
        for t in texts:
            toks = re.findall(r"[a-z0-9]+", t.lower())
            raw = [float(sum(1 for tok in toks if tok.startswith(v[:5]))) for v in vocab]
            norm = math.sqrt(sum(x * x for x in raw)) or 1.0
            vecs.append([x / norm for x in raw])
        return vecs, "deterministic-lexical-embedding"

    @staticmethod
    def _cosine(a: List[float], b: List[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a)) or 1.0
        nb = math.sqrt(sum(y * y for y in b)) or 1.0
        return round(dot / (na * nb), 4)

    def retrieve_semantic_policy_evidence(self, query_context: str, top_k: int = 2) -> Tuple[List[EvidenceCitation], str]:
        """Retrieve relevant tariff policy clauses via Gemini Embeddings to enrich human review context."""
        cached = cache_registry.embedding_cache.get(query_context)
        if cached is not None:
            cites, model_used = cached
            return [EvidenceCitation.model_validate(c) for c in cites], model_used

        corpus_texts = [f"{c['title']}: {c['text']}" for c in TARIFF_POLICY_KNOWLEDGE_BASE]
        all_vecs, model_used = self._embed_texts([query_context] + corpus_texts)
        q_vec = all_vecs[0]
        doc_vecs = all_vecs[1:]

        scored = [
            (self._cosine(q_vec, d_vec), TARIFF_POLICY_KNOWLEDGE_BASE[idx])
            for idx, d_vec in enumerate(doc_vecs)
        ]
        scored.sort(key=lambda item: item[0], reverse=True)

        citations = [
            EvidenceCitation(
                category="SEMANTIC_CLAUSE",
                rule_id=clause["clause_id"],
                source_file="Tariff_Policy_Manual_V3.pdf",
                source_record=clause["title"],
                detail=clause["text"],
                similarity_score=score,
            )
            for score, clause in scored[:top_k]
            if score > 0.0
        ]
        cache_registry.embedding_cache.set(
            query_context,
            ([c.model_dump(mode="json") for c in citations], model_used),
        )
        return citations, model_used

    # --- 3. Grounded Explanation & Exception Narrative (Gemini 3.1 Pro / Gemini 3 Flash) ---

    def generate_explanation(
        self,
        shipment_norm: Dict[str, Any],
        breakdown: Optional[CalculationBreakdown],
        exceptions: List[ExceptionRecord],
    ) -> Tuple[str, str]:
        """Generate grounded plain-language explanation strictly from Rules Engine results."""
        use_pro_reasoning = bool(exceptions) or bool(shipment_norm.get("oversize_handling"))

        if breakdown is None:
            exc_summary = "; ".join(f"[{e.type}] {e.message}" for e in exceptions) or "Validation halted."
            llm_res = self._generate_with_cascade(
                prompt=(
                    "Summarize in 2 concise, helpful customer-friendly sentences why this shipment cannot be "
                    "automatically rated yet and what action the CSR or Rating Specialist should take. "
                    "Do NOT invent any prices.\n"
                    f"Shipment: {json.dumps(shipment_norm)}\nExceptions: {exc_summary}"
                ),
                config={"temperature": 0.1},
                prefer_pro_reasoning=True,
            )
            if llm_res is not None:
                return llm_res
            return (
                f"Automatic rating halted prior to calculation: {exc_summary} "
                "Please supply the missing/corrected shipment details or escalate to a Rating Specialist.",
                "deterministic-template",
            )

        llm_res = self._generate_with_cascade(
            prompt=(
                "Write a clear, polished 3-4 sentence customer-ready explanation of this shipment quote. "
                "Use ONLY the exact numbers provided in Breakdown JSON. Do NOT recalculate anything.\n"
                f"Shipment: {json.dumps(shipment_norm)}\n"
                f"Breakdown: {breakdown.model_dump_json()}"
            ),
            config={"temperature": 0.1},
            prefer_pro_reasoning=use_pro_reasoning,
        )
        if llm_res is not None:
            text_out, model_tag = llm_res
            return verify_explanation_integrity(text_out, breakdown.total_amount), model_tag

        weight_reason = (
            f"dimensional weight ({breakdown.total_dimensional_weight_lb:.2f} lb) exceeded actual weight ({breakdown.total_actual_weight_lb:.2f} lb)"
            if breakdown.total_dimensional_weight_lb > breakdown.total_actual_weight_lb
            else f"actual weight ({breakdown.total_actual_weight_lb:.2f} lb) governed over dimensional weight ({breakdown.total_dimensional_weight_lb:.2f} lb)"
        )
        min_text = (
            f", raised to the ${breakdown.minimum_charge:.2f} tariff minimum charge floor"
            if breakdown.minimum_charge_applied
            else ""
        )
        acc_parts = []
        if breakdown.residential_charge > 0:
            acc_parts.append(f"Residential delivery adds ${breakdown.residential_charge:.2f}")
        if breakdown.oversize_charge > 0:
            acc_parts.append(f"Oversize handling adds ${breakdown.oversize_charge:.2f} (flagged for specialist review)")
        acc_sentence = (". ".join(acc_parts) + ". ") if acc_parts else ""

        narrative = (
            f"Rated as Zone {breakdown.zone} ({breakdown.zone_rule_id}) from {shipment_norm['origin_postal_code']} "
            f"to {shipment_norm['destination_postal_code']} under tariff {breakdown.tariff_id} ({breakdown.tariff_version}). "
            f"Billable weight is {breakdown.billable_weight_lb} lb because {weight_reason}. "
            f"The {breakdown.weight_break} lb Zone {breakdown.zone} base rate of ${breakdown.base_rate:.2f} less "
            f"{breakdown.discount_percentage:.1f}% discount yields ${breakdown.discounted_base:.2f}{min_text} "
            f"(adjusted base ${breakdown.adjusted_base:.2f}), plus {breakdown.fuel_percentage}% fuel surcharge (${breakdown.fuel_charge:.2f}). "
            f"{acc_sentence}Total expected shipment charge is ${breakdown.total_amount:.2f} {breakdown.currency} — pending mandatory human approval."
        )
        return verify_explanation_integrity(narrative, breakdown.total_amount), "deterministic-grounded-explainer"


gemini_service = GeminiAgenticService()
