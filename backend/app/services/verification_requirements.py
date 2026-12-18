"""Deterministic NGO/Fridge verification document requirements and benchmark scorecard.

The AI only extracts fields from uploaded documents. This module defines what the
organisation must upload, how each document is judged, and the numeric benchmark
that an Admin uses before a VERIFIED decision. AI output never certifies a document
and never auto-approves an organisation.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.models.core import Ngo, NgoDocument
from app.models.enums import RecipientType

BENCHMARK_VERIFIED_SCORE = 85.0
BENCHMARK_PARTIAL_SCORE = 60.0

MAX_UPLOAD_MB = 10
ALLOWED_MIME_TYPES: tuple[str, ...] = (
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/webp",
)


@dataclass(frozen=True, slots=True)
class DocumentRequirement:
    """One verification document type and the rules that apply to it."""

    code: str
    label: str
    description: str
    required: bool
    validity_required: bool = False
    accepted_mime_types: tuple[str, ...] = ALLOWED_MIME_TYPES
    max_size_mb: int = MAX_UPLOAD_MB


_SHELTER_REQUIREMENTS: tuple[DocumentRequirement, ...] = (
    DocumentRequirement(
        code="REGISTRATION_CERTIFICATE",
        label="Registration certificate",
        description=(
            "Certificate of incorporation, society registration, or trust deed "
            "issued by the competent authority."
        ),
        required=True,
        validity_required=False,
    ),
    DocumentRequirement(
        code="PAN_CARD",
        label="Organisation PAN card",
        description="PAN card issued in the legal name of the organisation.",
        required=True,
    ),
    DocumentRequirement(
        code="FSSAI_LICENSE",
        label="FSSAI licence",
        description=(
            "FSSAI registration or licence for the kitchen or food handling premises. "
            "Must show licence number and validity date."
        ),
        required=True,
        validity_required=True,
    ),
    DocumentRequirement(
        code="ADDRESS_PROOF",
        label="Premises address proof",
        description="Utility bill, rent agreement, or property document for the shelter address.",
        required=True,
    ),
    DocumentRequirement(
        code="AUTHORISED_SIGNATORY_ID",
        label="Authorised signatory identity",
        description=(
            "Government photo identity of the authorised signatory. Mask the ID number "
            "on the copy before upload."
        ),
        required=True,
    ),
    DocumentRequirement(
        code="FOOD_SAFETY_DECLARATION",
        label="Food safety declaration",
        description=(
            "Signed declaration that the organisation follows FSSAI hot-holding, "
            "chilled, and frozen storage rules."
        ),
        required=True,
    ),
    DocumentRequirement(
        code="BANK_ACCOUNT_PROOF",
        label="Bank account proof",
        description="Cancelled cheque or bank statement header for the organisation account.",
        required=False,
    ),
    DocumentRequirement(
        code="NGO_DARPAN",
        label="NGO Darpan registration",
        description="NGO Darpan unique ID certificate, if registered.",
        required=False,
    ),
)

_FRIDGE_REQUIREMENTS: tuple[DocumentRequirement, ...] = (
    DocumentRequirement(
        code="REGISTRATION_CERTIFICATE",
        label="Registration certificate or authority letter",
        description=(
            "Registration certificate of the hosting body, or a letter from the local "
            "municipal authority permitting the community fridge."
        ),
        required=True,
    ),
    DocumentRequirement(
        code="FSSAI_LICENSE",
        label="FSSAI licence",
        description="FSSAI registration or licence for the fridge location.",
        required=True,
        validity_required=True,
    ),
    DocumentRequirement(
        code="ADDRESS_PROOF",
        label="Fridge location proof",
        description="Utility bill, rent agreement, or property document for the fridge site.",
        required=True,
    ),
    DocumentRequirement(
        code="REFRIGERATOR_CAPACITY_PROOF",
        label="Refrigerator capacity proof",
        description=(
            "Photo of the refrigerator with capacity label in litres and lock or enclosure."
        ),
        required=True,
    ),
    DocumentRequirement(
        code="TEMPERATURE_MONITORING_PROOF",
        label="Temperature monitoring proof",
        description=(
            "Photo of the thermometer or data logger used to keep the fridge at 5 C or below."
        ),
        required=True,
    ),
    DocumentRequirement(
        code="VOLUNTEER_SAFEGUARDING_DECLARATION",
        label="Volunteer safeguarding declaration",
        description="Signed declaration listing the volunteers who clean and check the fridge.",
        required=True,
    ),
    DocumentRequirement(
        code="FOOD_HANDLER_TRAINING",
        label="Food handler training certificate",
        description="FSSAI FoSTaC or equivalent training certificate for the fridge operator.",
        required=False,
    ),
)

_REQUIREMENTS_BY_TYPE: dict[RecipientType, tuple[DocumentRequirement, ...]] = {
    RecipientType.NGO_SHELTER: _SHELTER_REQUIREMENTS,
    RecipientType.COMMUNITY_FRIDGE: _FRIDGE_REQUIREMENTS,
}

BENCHMARK_RUBRIC: dict[str, Any] = {
    "verified_score_threshold": BENCHMARK_VERIFIED_SCORE,
    "partial_score_threshold": BENCHMARK_PARTIAL_SCORE,
    "weights": {
        "required_documents_present": 40,
        "documents_extracted_cleanly": 15,
        "documents_unexpired": 10,
        "organisation_name_match": 10,
        "registration_number_match": 15,
        "no_adversarial_content": 10,
    },
    "hard_fail_conditions": [
        "Any required document is missing.",
        "Any document has injection_detected=true or extraction_status=FLAGGED.",
        "Any document with a detected expiry date is already expired.",
        "AI output never counts as approval; an Admin must record the final decision.",
    ],
    "advisory_only": True,
    "human_decision_required": True,
}


def requirements_for(recipient_type: RecipientType) -> tuple[DocumentRequirement, ...]:
    """Return the ordered document checklist for an NGO shelter or community fridge."""
    return _REQUIREMENTS_BY_TYPE.get(recipient_type, _SHELTER_REQUIREMENTS)


def document_type_codes(recipient_type: RecipientType) -> set[str]:
    """Return all accepted document type codes for a recipient type."""
    return {req.code for req in requirements_for(recipient_type)}


def _normalize_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _token_overlap(left: str, right: str) -> float:
    left_tokens = {t for t in _normalize_text(left).split() if len(t) > 2}
    right_tokens = {t for t in _normalize_text(right).split() if len(t) > 2}
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / max(1, min(len(left_tokens), len(right_tokens)))


def _normalize_reg(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", value).upper()


def _parse_date(value: str) -> datetime | None:
    text = value.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%d %b %Y", "%b %d %Y"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    match = re.search(r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b", text)
    if match:
        try:
            return datetime(
                int(match.group(1)), int(match.group(2)), int(match.group(3)), tzinfo=UTC
            )
        except ValueError:
            return None
    return None


@dataclass(slots=True)
class ScorecardItem:
    """Per-document result inside the verification scorecard."""

    document_type: str
    label: str
    required: bool
    uploaded: bool
    extraction_status: str | None = None
    expired: bool = False
    expiry_date: str | None = None
    injection_detected: bool = False
    document_id: str | None = None
    issues: list[str] = field(default_factory=list)


def build_verification_scorecard(
    ngo: Ngo,
    documents: Sequence[NgoDocument],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Score an organisation against its document checklist and benchmark rubric.

    This is an advisory, deterministic scorecard. The Admin still records the final
    VERIFIED or REJECTED decision through the decision endpoint.
    """
    current = now or datetime.now(UTC)
    requirements = requirements_for(ngo.recipient_type)
    docs_by_type: dict[str, list[NgoDocument]] = {}
    for doc in documents:
        docs_by_type.setdefault(doc.document_type.upper(), []).append(doc)

    checklist: list[ScorecardItem] = []
    accepted_codes = {req.code for req in requirements}
    unknown_documents: list[ScorecardItem] = []

    missing_required: list[str] = []
    clean_docs = 0
    total_uploaded = 0
    unexpired_count = 0
    expiry_tracked = 0
    any_expired = False
    any_injection = False
    org_name_matched = False
    reg_number_matched = False
    hard_fail_reasons: list[str] = []

    def evaluate_doc(req: DocumentRequirement, doc: NgoDocument) -> ScorecardItem:
        nonlocal clean_docs, total_uploaded, unexpired_count, expiry_tracked
        nonlocal any_expired, any_injection, org_name_matched, reg_number_matched

        total_uploaded += 1
        summary: dict[str, Any] = dict(doc.extracted_summary or {})
        issues: list[str] = []
        expired = False
        expiry_value: str | None = None

        status = (doc.extraction_status or "PENDING").upper()
        injection = bool(summary.get("injection_detected", False))
        if injection or status == "FLAGGED":
            any_injection = True
            issues.append("Adversarial instruction pattern detected in document text.")
        if status == "COMPLETED":
            clean_docs += 1
        elif status != "FLAGGED":
            issues.append(f"Extraction status is {status}.")

        visible_dates = [str(d) for d in summary.get("visible_dates", []) or []]
        parsed_dates = [(_parse_date(d), d) for d in visible_dates]
        valid_dates = [(dt, raw) for dt, raw in parsed_dates if dt is not None]
        if valid_dates:
            latest = max(dt for dt, _ in valid_dates)
            expiry_value = latest.date().isoformat()
            if req.validity_required:
                expiry_tracked += 1
                if latest < current:
                    expired = True
                    any_expired = True
                    issues.append(f"Document appears expired on {expiry_value}.")
                else:
                    unexpired_count += 1
        elif req.validity_required:
            expiry_tracked += 1
            issues.append("No validity date could be extracted; Admin must check the original.")

        extracted_org = summary.get("extracted_org_name")
        if isinstance(extracted_org, str) and extracted_org.strip():
            if (
                _token_overlap(extracted_org, ngo.legal_name) >= 0.6
                or _token_overlap(extracted_org, ngo.display_name) >= 0.6
            ):
                org_name_matched = True
            else:
                issues.append("Extracted organisation name does not match the application.")

        extracted_reg = summary.get("extracted_registration_number")
        if isinstance(extracted_reg, str) and extracted_reg.strip():
            app_reg = ngo.registration_number or ""
            a = _normalize_reg(extracted_reg)
            b = _normalize_reg(app_reg)
            if a and b and (a in b or b in a):
                reg_number_matched = True
            else:
                issues.append("Extracted registration number does not match the application.")
        elif req.code in {"REGISTRATION_CERTIFICATE", "FSSAI_LICENSE"}:
            issues.append("Registration or licence number was not extracted.")

        summary_types = summary.get("document_type_guess")
        if (
            isinstance(summary_types, str)
            and summary_types
            and summary_types.upper() not in {"UNKNOWN", req.code}
        ):
            issues.append(f"AI guessed document type {summary_types}, expected {req.code}.")

        return ScorecardItem(
            document_type=req.code,
            label=req.label,
            required=req.required,
            uploaded=True,
            extraction_status=status,
            expired=expired,
            expiry_date=expiry_value,
            injection_detected=injection,
            document_id=str(doc.id),
            issues=issues,
        )

    for req in requirements:
        candidates = docs_by_type.get(req.code, [])
        if not candidates:
            checklist.append(
                ScorecardItem(
                    document_type=req.code,
                    label=req.label,
                    required=req.required,
                    uploaded=False,
                    issues=["Required document not uploaded."] if req.required else [],
                )
            )
            if req.required:
                missing_required.append(req.code)
            continue
        # Use the most recently uploaded document for the checklist item.
        latest_doc = max(candidates, key=lambda d: d.uploaded_at or current)
        checklist.append(evaluate_doc(req, latest_doc))

    for code, docs in docs_by_type.items():
        if code in accepted_codes:
            continue
        for doc in docs:
            unknown_documents.append(
                ScorecardItem(
                    document_type=code,
                    label=code.replace("_", " ").title(),
                    required=False,
                    uploaded=True,
                    extraction_status=(doc.extraction_status or "PENDING").upper(),
                    injection_detected=bool(
                        (doc.extracted_summary or {}).get("injection_detected")
                    ),
                    document_id=str(doc.id),
                    issues=["Document type is not part of the checklist."],
                )
            )

    required_count = sum(1 for req in requirements if req.required)
    present_required = required_count - len(missing_required)
    required_score = 40.0 * present_required / required_count if required_count > 0 else 40.0
    extraction_score = 15.0 * (clean_docs / total_uploaded) if total_uploaded > 0 else 0.0
    expiry_score = (
        10.0
        if expiry_tracked > 0 and unexpired_count == expiry_tracked
        else (0.0 if expiry_tracked > 0 else 10.0)
    )
    org_score = 10.0 if org_name_matched else 0.0
    reg_score = 15.0 if reg_number_matched else 0.0
    injection_score = 0.0 if any_injection else 10.0

    total_score = round(
        required_score + extraction_score + expiry_score + org_score + reg_score + injection_score,
        2,
    )

    hard_fail_reasons.extend(f"Missing required document: {code}" for code in missing_required)
    if any_injection:
        hard_fail_reasons.append("At least one document contains adversarial instruction patterns.")
    if any_expired:
        hard_fail_reasons.append("At least one document is expired.")
    if ngo.verification_status.value in {"APPLICATION_DRAFT"}:
        hard_fail_reasons.append("Application is not yet submitted for review.")

    if any_injection or any_expired:
        band = "INSUFFICIENT"
    elif not missing_required and total_score >= BENCHMARK_VERIFIED_SCORE:
        band = "MEETS_BENCHMARK"
    elif total_score >= BENCHMARK_PARTIAL_SCORE and len(missing_required) <= 1:
        band = "PARTIAL"
    else:
        band = "INSUFFICIENT"

    score_breakdown = {
        "required_documents_present": round(required_score, 2),
        "documents_extracted_cleanly": round(extraction_score, 2),
        "documents_unexpired": round(expiry_score, 2),
        "organisation_name_match": round(org_score, 2),
        "registration_number_match": round(reg_score, 2),
        "no_adversarial_content": round(injection_score, 2),
    }

    return {
        "recipient_type": ngo.recipient_type.value,
        "score": total_score,
        "max_score": 100.0,
        "benchmark_band": band,
        "benchmark_verified_score": BENCHMARK_VERIFIED_SCORE,
        "benchmark_partial_score": BENCHMARK_PARTIAL_SCORE,
        "score_breakdown": score_breakdown,
        "rubric": BENCHMARK_RUBRIC,
        "missing_required_documents": missing_required,
        "hard_fail_reasons": hard_fail_reasons,
        "checklist": [
            {
                "document_type": item.document_type,
                "label": item.label,
                "required": item.required,
                "uploaded": item.uploaded,
                "extraction_status": item.extraction_status,
                "expired": item.expired,
                "expiry_date": item.expiry_date,
                "injection_detected": item.injection_detected,
                "document_id": item.document_id,
                "issues": item.issues,
            }
            for item in checklist
        ],
        "extra_documents": [
            {
                "document_type": item.document_type,
                "document_id": item.document_id,
                "extraction_status": item.extraction_status,
                "injection_detected": item.injection_detected,
                "issues": item.issues,
            }
            for item in unknown_documents
        ],
        "advisory_only": True,
        "human_decision_required": True,
        "generated_at": current.isoformat(),
    }


def serialize_requirements(recipient_type: RecipientType) -> dict[str, Any]:
    """Serialize the checklist and benchmark rubric for API consumers."""
    return {
        "recipient_type": recipient_type.value,
        "max_upload_mb": MAX_UPLOAD_MB,
        "allowed_mime_types": list(ALLOWED_MIME_TYPES),
        "documents": [
            {
                "code": req.code,
                "label": req.label,
                "description": req.description,
                "required": req.required,
                "validity_required": req.validity_required,
                "accepted_mime_types": list(req.accepted_mime_types),
                "max_size_mb": req.max_size_mb,
            }
            for req in requirements_for(recipient_type)
        ],
        "benchmark_rubric": BENCHMARK_RUBRIC,
    }
