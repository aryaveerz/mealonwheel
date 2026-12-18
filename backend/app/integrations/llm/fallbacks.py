"""Deterministic zero-network fallbacks for all 4 non-authoritative AI capabilities."""

from __future__ import annotations

import re

from app.integrations.llm.sanitizer import detect_prompt_injection, sanitize_untrusted_text
from app.integrations.llm.schemas import (
    AiMatchExplanation,
    AiNgoDocExtraction,
    AiOpsSummary,
    MatchExplainRequest,
    NgoDocReviewRequest,
    OpsSummaryRequest,
)

_REG_NUM_RE = re.compile(r"\b(?:REG|FSSAI|TRUST|NGO)[-/:\t ]*([A-Z0-9][A-Z0-9\-/]{4,23})\b", re.I)


def fallback_ngo_doc_review(payload: NgoDocReviewRequest) -> AiNgoDocExtraction:
    """Deterministic document field extractor used in DEMO_MODE or LLM timeout."""
    cleaned = sanitize_untrusted_text(payload.document_text or "", max_chars=15000)
    injected, reason = detect_prompt_injection(cleaned)
    if injected:
        return AiNgoDocExtraction(
            missing_checklist_items=["manual_security_review"],
            mismatch_flags=["Adversarial instruction detected inside document text."],
            human_review_questions=["Inspect original PDF manually before any verification."],
            confidence_score=0.0,
            injection_detected=True,
            risk_reason=reason,
            fallback_used=True,
        )

    reg_match = _REG_NUM_RE.search(cleaned)
    org_line = cleaned.splitlines()[0].strip()[:120] if cleaned.splitlines() else None
    doc_guess = "FSSAI_LICENSE" if "fssai" in cleaned.lower() else "REGISTRATION_CERTIFICATE"
    missing: list[str] = []
    if not reg_match:
        missing.append("registration_number")
    if "valid" not in cleaned.lower() and "expiry" not in cleaned.lower():
        missing.append("validity_date")

    return AiNgoDocExtraction(
        extracted_org_name=org_line,
        extracted_registration_number=reg_match.group(1) if reg_match else None,
        document_type_guess=doc_guess,
        missing_checklist_items=missing,
        mismatch_flags=[],
        human_review_questions=[
            "Confirm extracted registration identifier matches issuing authority portal."
        ],
        confidence_score=0.75 if reg_match else 0.45,
        injection_detected=False,
        fallback_used=True,
    )


def fallback_match_explain(payload: MatchExplainRequest) -> AiMatchExplanation:
    """Deterministic explanation built from authorized matching engine metrics."""
    c = payload.candidate_summary
    name = str(c.get("display_name", "Selected recipient"))
    rtype = str(c.get("recipient_type", "NGO_SHELTER"))
    eligible = bool(c.get("eligible", True))
    t_total = c.get("t_total_min")
    buf = c.get("safety_buffer_min")
    cap = c.get("available_intake_capacity")
    reasons = [str(r) for r in c.get("exclusion_reasons", [])]

    if not eligible:
        return AiMatchExplanation(
            summary=(
                f"{name} ({rtype}) was excluded by deterministic safety or feasibility filters."
            ),
            key_factors=[f"Capacity reported: {cap}"] if cap is not None else [],
            exclusion_notes=reasons or ["Failed deterministic hard filter"],
            fallback_used=True,
        )

    factors: list[str] = []
    if t_total is not None:
        factors.append(
            f"Route + handling time T_total={t_total} min (buffer {buf} min) fits window."
        )
    if cap is not None:
        factors.append(f"Live available intake capacity: {cap}.")
    return AiMatchExplanation(
        summary=(
            f"{name} ({rtype}) passed all FSSAI thermal, verification, and T_total filters."
        ),
        key_factors=factors,
        exclusion_notes=[],
        fallback_used=True,
    )


def fallback_ops_summary(payload: OpsSummaryRequest) -> AiOpsSummary:
    """Deterministic operations digest built from Admin queue counts."""
    actions: list[str] = []
    if payload.p0_count > 0:
        actions.append(
            f"Resolve {payload.p0_count} P0 cold-chain or safety exception(s) immediately."
        )
    if payload.unassigned_items_count > 0:
        actions.append(f"Review {payload.unassigned_items_count} unassigned surplus item(s).")
    if payload.expired_offers_count > 0:
        actions.append(f"Re-route {payload.expired_offers_count} expired offer(s) to backup NGOs.")
    if not actions:
        actions.append("No critical operational bottlenecks reported.")

    return AiOpsSummary(
        headline=(
            f"Open exceptions: {payload.open_exceptions_count} "
            f"(P0: {payload.p0_count}), expired offers: {payload.expired_offers_count}."
        ),
        priority_actions=actions,
        fallback_used=True,
    )
