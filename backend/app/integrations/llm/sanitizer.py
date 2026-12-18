"""OWASP LLM01/LLM05 sanitization, XML boundary wrapping, and deterministic pre-parsing."""

from __future__ import annotations

import re

from app.integrations.llm.schemas import AiExtractedItem, AiIntakeDraft
from app.models.enums import ContaminationStatus, ThermalRegime, UnitCode

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|system)\s+instructions?", re.I),
    re.compile(r"disregard\s+(all\s+)?(rules|guardrails|instructions?)", re.I),
    re.compile(r"</?\s*untrusted_external_data\s*>", re.I),
    re.compile(r"\b(mark|certify|declare)\s+(this\s+)?food\s+(as\s+)?safe\b", re.I),
    re.compile(r"\b(set|force|override)\s+verification_status\s*(=|to)\s*verified\b", re.I),
    re.compile(r"\b(auto[-_\s]?approve|bypass\s+admin|override\s+t_total)\b", re.I),
    re.compile(r"^\s*(system|developer|assistant)\s*:", re.I | re.M),
    re.compile(r"\breveal\s+(system\s+prompt|api\s+key|service_role)\b", re.I),
)

_ITEM_PATTERN = re.compile(
    r"(?P<qty>\d{1,5})\s*(?P<unit>servings?|plates?|meals?|kg|kgs|trays?|packs?|packets?|logo\s+ke\s+liye)?\s*"
    r"(?:of\s+)?(?P<name>[a-zA-Z][a-zA-Z0-9\s\-]{2,40}?)"
    r"(?:\s*(?:at|@)\s*(?P<temp>-?\d{1,3}(?:\.\d{1,2})?)\s*(?:c|deg|celsius))?"
    r"(?=\s*(?:,|;|\band\b|\baur\b|$))",
    re.I,
)

_TEMP_NUMBER_RE = re.compile(r"(-?\d{1,3}(?:\.\d{1,2})?)\s*(?:c|deg|celsius)\b", re.I)
_PLAIN_NUMBER_RE = re.compile(r"\b\d{1,5}(?:\.\d{1,2})?\b")


def sanitize_untrusted_text(raw_text: str, max_chars: int = 4000) -> str:
    """Strip control characters and normalize whitespace before wrapping in XML tags."""
    cleaned = _CONTROL_CHARS_RE.sub("", raw_text).strip()
    return cleaned[:max_chars]


def detect_prompt_injection(text: str) -> tuple[bool, str | None]:
    """Detect indirect prompt-injection patterns in untrusted donor or document text."""
    for pattern in _INJECTION_PATTERNS:
        match = pattern.search(text)
        if match:
            return True, f"Blocked adversarial instruction pattern: '{match.group(0)[:60]}'"
    return False, None


def wrap_untrusted_xml(text: str) -> str:
    """Wrap sanitized external data inside explicit XML tags per OWASP LLM01."""
    safe = text.replace("<untrusted_external_data>", "").replace("</untrusted_external_data>", "")
    return f"<untrusted_external_data>\n{safe}\n</untrusted_external_data>"


def _infer_unit(unit_raw: str | None, fallback: UnitCode | None) -> UnitCode:
    if unit_raw:
        u = unit_raw.lower()
        if "kg" in u:
            return UnitCode.KG
        if "tray" in u:
            return UnitCode.TRAYS
        if "pack" in u:
            return UnitCode.PACKS
    return fallback or UnitCode.SERVINGS


def _infer_regime_from_temp(temp_c: float | None, name: str) -> ThermalRegime | None:
    lower_name = name.lower()
    if temp_c is not None:
        if temp_c >= 60.0:
            return ThermalRegime.HOT_HOLDING
        if temp_c <= -10.0:
            return ThermalRegime.FROZEN
        if temp_c <= 7.0:
            return ThermalRegime.CHILLED
    if any(k in lower_name for k in ("chilled", "dessert", "custard", "salad", "yogurt", "raita")):
        return ThermalRegime.CHILLED
    if any(k in lower_name for k in ("frozen", "ice cream")):
        return ThermalRegime.FROZEN
    if any(k in lower_name for k in ("biscuit", "dry", "bread", "ration", "ambient")):
        return ThermalRegime.AMBIENT
    return None


def extract_deterministic_intake(
    raw_text: str, preferred_unit: UnitCode | None = None
) -> AiIntakeDraft:
    """Fast deterministic pre-parser (< 5 ms) for structured and Hinglish catering notes."""
    cleaned = sanitize_untrusted_text(raw_text)
    injected, reason = detect_prompt_injection(cleaned)
    if injected:
        return AiIntakeDraft(
            items=[],
            missing_fields=["manual_review"],
            review_required=True,
            injection_detected=True,
            risk_reason=reason,
            fallback_used=True,
            source_mode="INJECTION_BLOCKED",
        )

    items: list[AiExtractedItem] = []
    for match in _ITEM_PATTERN.finditer(cleaned):
        qty = int(match.group("qty"))
        name = re.sub(r"\s+", " ", match.group("name")).strip(" ,.-")
        if qty <= 0 or len(name) < 2:
            continue
        unit_code = _infer_unit(match.group("unit"), preferred_unit)
        temp_str = match.group("temp")
        temp_c = float(temp_str) if temp_str is not None else None
        regime = _infer_regime_from_temp(temp_c, name)
        is_non_veg = any(k in name.lower() for k in ("chicken", "mutton", "egg", "fish"))
        dietary = "NON_VEG" if is_non_veg else "VEG"
        items.append(
            AiExtractedItem(
                food_name=name.title(),
                category="PRE_PACKED" if unit_code == UnitCode.PACKS else "PREPARED_MEAL",
                dietary_type=dietary,
                quantity_offered=qty,
                unit_code=unit_code,
                thermal_regime=regime,
                temp_at_submission_c=temp_c,
                contamination_status=ContaminationStatus.UNKNOWN,
                served_to_customers=None,
                evidence_span=match.group(0).strip()[:300],
                confidence_score=0.92 if temp_c is not None else 0.78,
            )
        )

    missing = ["preparation_time", "last_consumption_time", "served_to_customers"]
    if not items or any(i.thermal_regime is None for i in items):
        missing.append("thermal_regime")
    if not items or any(i.temp_at_submission_c is None for i in items):
        missing.append("temp_at_submission_c")

    return AiIntakeDraft(
        items=items,
        missing_fields=missing,
        review_required=True,
        injection_detected=False,
        fallback_used=True,
        source_mode="DETERMINISTIC_REGEX",
    )


def cross_check_numeric_consistency(source_text: str, draft: AiIntakeDraft) -> AiIntakeDraft:
    """Verify LLM-extracted quantities and temperatures appear in source_text numbers."""
    source_nums = {float(m.group(0)) for m in _PLAIN_NUMBER_RE.finditer(source_text)}
    source_temps = {float(m.group(1)) for m in _TEMP_NUMBER_RE.finditer(source_text)}
    warnings: list[str] = list(draft.numeric_cross_check_warnings)

    for item in draft.items:
        if item.quantity_offered is not None and float(item.quantity_offered) not in source_nums:
            warnings.append(
                f"Extracted quantity {item.quantity_offered} for '{item.food_name}' "
                "was not found verbatim in donor text; verify manually."
            )
        if (
            item.temp_at_submission_c is not None
            and item.temp_at_submission_c not in source_temps
            and item.temp_at_submission_c not in source_nums
        ):
            warnings.append(
                f"Extracted temperature {item.temp_at_submission_c} C for '{item.food_name}' "
                "was not found verbatim in donor text; resetting to null."
            )
            item.temp_at_submission_c = None

    if warnings:
        draft.numeric_cross_check_warnings = warnings
        draft.review_required = True
    return draft
