"""4-role non-authoritative AI endpoints with strict rate limits and OWASP guardrails."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db, get_session_factory
from app.core.exceptions import AppError
from app.core.rate_limit import rate_limit_key, rate_limiter
from app.core.security import AuthenticatedActor, get_current_actor, require_roles
from app.integrations.llm.client import GeminiStructuredClient
from app.integrations.llm.schemas import (
    AiIntakeDraft,
    AiMatchExplanation,
    AiOpsSummary,
    IntakeExtractRequest,
    MatchExplainRequest,
    NgoDocReviewJobResponse,
    NgoDocReviewRequest,
    OpsSummaryRequest,
)
from app.integrations.storage import LocalSignedStorageProvider, get_storage_provider
from app.models.core import NgoDocument
from app.models.enums import PrimaryRole
from app.services.document_text import extract_text_from_bytes

router = APIRouter(prefix="/api/v1/ai", tags=["ai"])


def _read_local_document_text(doc: NgoDocument, settings: Settings) -> str:
    """Read uploaded document bytes from local storage and extract readable text."""
    provider = get_storage_provider(settings)
    if not isinstance(provider, LocalSignedStorageProvider):
        return ""
    try:
        target: Path = provider.resolve_local_file(
            settings.storage_bucket_ngo_docs, doc.storage_path
        )
        if not target.exists():
            return ""
        data = target.read_bytes()
    except Exception:
        return ""
    return extract_text_from_bytes(data, doc.mime_type)


async def _run_doc_review_background(
    document_id: uuid.UUID,
    payload: NgoDocReviewRequest,
    settings: Settings,
) -> None:
    """Execute async NGO/Fridge document extraction and persist summary to ngo_documents."""
    client = GeminiStructuredClient(settings)
    factory = get_session_factory()
    async with factory() as db:
        doc = await db.scalar(select(NgoDocument).where(NgoDocument.id == document_id))
        if doc is None:
            return
        try:
            extraction = await client.review_ngo_document(payload, db=db)
            doc.extraction_status = "FLAGGED" if extraction.injection_detected else "COMPLETED"
            summary = extraction.model_dump()
            if payload.document_text is None:
                summary["text_extracted_from_file"] = False
                summary["manual_extraction_required"] = True
            doc.extracted_summary = summary
        except Exception:
            doc.extraction_status = "FAILED"
        await db.commit()


@router.post("/intake-extract", response_model=AiIntakeDraft)
async def ai_intake_extract(
    request: Request,
    payload: IntakeExtractRequest,
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.DONOR, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AiIntakeDraft:
    """Extract an unconfirmed AiIntakeDraft from donor text (10 req/min AI limit)."""
    rate_limiter.check(
        f"ai:{rate_limit_key(request, str(actor.user_id))}",
        settings.rate_limit_ai_per_min,
    )
    client = GeminiStructuredClient(settings)
    draft = await client.extract_intake(payload, db=db)
    if draft.injection_detected:
        raise AppError(
            code="PROMPT_INJECTION_DETECTED",
            message="Untrusted input contained disallowed instruction patterns.",
            status_code=status.HTTP_400_BAD_REQUEST,
            details={"risk_reason": draft.risk_reason},
        )
    return draft


@router.post(
    "/ngo-doc-review",
    response_model=NgoDocReviewJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def ai_ngo_doc_review(
    request: Request,
    payload: NgoDocReviewRequest,
    background_tasks: BackgroundTasks,
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> NgoDocReviewJobResponse:
    """Trigger async NGO/Community Fridge document extraction for Admin review."""
    rate_limiter.check(
        f"ai:{rate_limit_key(request, str(actor.user_id))}",
        settings.rate_limit_ai_per_min,
    )
    stmt = select(NgoDocument).where(NgoDocument.ngo_id == payload.ngo_id)
    if payload.document_id is not None:
        stmt = stmt.where(NgoDocument.id == payload.document_id)
    else:
        stmt = stmt.order_by(NgoDocument.uploaded_at.desc())
    doc = await db.scalar(stmt)
    if doc is None:
        raise AppError(
            code="DOCUMENT_NOT_FOUND",
            message="NGO document not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    document_text = payload.document_text
    if document_text is None:
        extracted = _read_local_document_text(doc, settings)
        document_text = extracted if len(extracted.strip()) >= 5 else None

    doc.extraction_status = "PROCESSING"
    await db.commit()
    job_payload = NgoDocReviewRequest(
        ngo_id=payload.ngo_id,
        document_id=doc.id,
        document_text=document_text,
    )
    background_tasks.add_task(_run_doc_review_background, doc.id, job_payload, settings)
    return NgoDocReviewJobResponse(
        ngo_id=payload.ngo_id,
        document_id=doc.id,
        document_type=doc.document_type,
        extraction_status="PROCESSING",
        message=(
            "Document extraction queued; poll GET /api/v1/admin/ngos/{ngo_id}."
            if document_text is not None
            else (
                "Document text could not be read automatically; queued for manual review "
                "and marked in the scorecard."
            )
        ),
    )


@router.post("/match-explain", response_model=AiMatchExplanation)
async def ai_match_explain(
    request: Request,
    payload: MatchExplainRequest,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AiMatchExplanation:
    """Read-only explanation of deterministic matching factors and T_total feasibility."""
    rate_limiter.check(
        f"ai:{rate_limit_key(request, str(actor.user_id))}",
        settings.rate_limit_ai_per_min,
    )
    client = GeminiStructuredClient(settings)
    return await client.explain_match(payload, db=db)


@router.post("/ops-summary", response_model=AiOpsSummary)
async def ai_ops_summary(
    request: Request,
    payload: OpsSummaryRequest,
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AiOpsSummary:
    """Read-only Admin operations digest summarizing exceptions and unassigned items."""
    rate_limiter.check(
        f"ai:{rate_limit_key(request, str(actor.user_id))}",
        settings.rate_limit_ai_per_min,
    )
    client = GeminiStructuredClient(settings)
    return await client.summarize_ops(payload, db=db)
