"""Document intake and the accept or reject decision on each version."""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.screening import DeclaredStatus, declared_status, screen
from app.domain.terms import Role
from app.domain.versions import VersionKind
from app.errors import ConflictError, InvalidInputError, TooLargeError, invalid_fields
from app.extraction.candidates import Paragraph
from app.extraction.patterns import read_terms
from app.integrations.pdf import ExtractedParagraph, PdfLimits, PdfRejectedError, extract_paragraphs
from app.integrations.storage import DocumentStore
from app.persistence.models import (
    Agreement,
    Case,
    DocumentFlag,
    DocumentStatus,
    DocumentVersion,
    EvidenceSpan,
    Origin,
)
from app.schemas import VersionReview

from .actor import Actor
from .cases import check_revision, get_case, get_document, lock_case, record
from .inputs import commit_change, document_label

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True, slots=True)
class Upload:
    role: Role
    kind: VersionKind
    filename: str
    data: bytes


def ingest(
    session: Session,
    store: DocumentStore,
    limits: PdfLimits,
    max_bytes: int,
    actor: Actor,
    case_id: uuid.UUID,
    upload: Upload,
) -> DocumentVersion:
    """Parse, screen and file one PDF as a new draft version."""
    get_case(session, actor, case_id)
    if len(upload.data) > max_bytes:
        raise TooLargeError(
            "file_too_large", f"The file is larger than {max_bytes // (1024 * 1024)} MB."
        )
    # Parsing is slow and untrusted, so it happens before any lock is taken.
    try:
        page_count, paragraphs = extract_paragraphs(upload.data, limits)
    except PdfRejectedError as error:
        raise InvalidInputError(error.code, error.message) from error

    case = lock_case(session, actor, case_id)
    agreement = _agreement(session, case, upload.role)
    sha256 = hashlib.sha256(upload.data).hexdigest()
    _refuse_duplicate(session, case, sha256)
    amends_id = _amendment_base(session, agreement) if _is_amendment(upload) else None

    texts = [paragraph.text for paragraph in paragraphs]
    document_id = uuid.uuid4()
    document = DocumentVersion(
        id=document_id,
        case_id=case.id,
        agreement_id=agreement.id,
        kind=upload.kind,
        version_no=_next_version(session, agreement, upload.kind),
        status=DocumentStatus.DRAFT,
        declared_status=declared_status(texts),
        amends_id=amends_id,
        filename=safe_filename(upload.filename),
        sha256=sha256,
        byte_size=len(upload.data),
        page_count=page_count,
        storage_key=store.key_for(case.id, document_id),
        uploaded_by=actor.name,
    )
    session.add(document)
    session.flush()
    spans = [
        EvidenceSpan(id=uuid.uuid4(), document_id=document_id, **p.model_dump()) for p in paragraphs
    ]
    session.add_all(spans)
    session.flush()
    session.add_all(_screening_flags(document, upload.role, paragraphs, spans))
    label = document_label(upload.role, upload.kind, document.version_no)
    record(
        session,
        case,
        actor,
        "document_uploaded",
        f"Uploaded {label} as a draft",
        document_id=document_id,
    )

    store.save(document.storage_key, upload.data)
    try:
        commit_change(session, case, actor, f"{label} was uploaded")
    except BaseException:
        store.discard(document.storage_key)
        raise
    return document


def review_version(
    session: Session,
    actor: Actor,
    case_id: uuid.UUID,
    document_id: uuid.UUID,
    kind: VersionKind,
    review: VersionReview,
) -> DocumentVersion:
    """Accept or reject a version. Only accepted versions can become operative."""
    case = lock_case(session, actor, case_id)
    check_revision(case, review.expected_revision)
    document = get_document(session, case, document_id)
    if document.kind is not kind:
        raise InvalidInputError("wrong_document_kind", f"This document is not an {kind.value}.")
    label = document_label(document.agreement.role, document.kind, document.version_no)

    if review.decision == "accept":
        if document.status is DocumentStatus.REJECTED:
            _refuse_duplicate(session, case, document.sha256)
        _check_acceptance(session, document, review)
        document.status = DocumentStatus.ACCEPTED
        document.acceptance_span_id = review.acceptance_span_id
        document.supersedes_id = review.supersedes_id
        action, verb = "version_accepted", "accepted"
    else:
        document.status = DocumentStatus.REJECTED
        document.supersedes_id = None
        action, verb = "version_rejected", "rejected"
    document.status_by = actor.name
    document.status_at = datetime.now(UTC)
    document.status_reason = review.rationale
    record(
        session,
        case,
        actor,
        action,
        f"{label} {verb}",
        reason=review.rationale,
        document_id=document.id,
    )
    commit_change(session, case, actor, f"{label} was {verb}")
    return document


def safe_filename(filename: str) -> str:
    """Keep a readable name for display. It is never used to build a path."""
    name = _CONTROL.sub("", re.split(r"[\\/]", filename)[-1]).strip(" .")
    return name[-160:] or "document.pdf"


def _check_acceptance(session: Session, document: DocumentVersion, review: VersionReview) -> None:
    if document.declared_status is DeclaredStatus.DRAFT:
        raise InvalidInputError(
            "document_is_draft",
            "This document says it is a draft. Upload the executed version and accept that one.",
        )
    span = session.get(EvidenceSpan, review.acceptance_span_id or uuid.UUID(int=0))
    if span is None or span.document_id != document.id:
        raise invalid_fields(
            "Acceptance needs evidence.",
            ("acceptance_span_id", "Cite the paragraph in this document that records acceptance."),
        )
    if review.supersedes_id is not None:
        replaced = session.get(DocumentVersion, review.supersedes_id)
        if (
            replaced is None
            or replaced.id == document.id
            or replaced.agreement_id != document.agreement_id
            or replaced.kind is not document.kind
            or replaced.status is not DocumentStatus.ACCEPTED
        ):
            raise invalid_fields(
                "That version cannot be superseded.",
                ("supersedes_id", "Choose another accepted version of the same agreement."),
            )


def _agreement(session: Session, case: Case, role: Role) -> Agreement:
    query = select(Agreement).where(Agreement.case_id == case.id, Agreement.role == role)
    return session.scalars(query).one()


def _refuse_duplicate(session: Session, case: Case, sha256: str) -> None:
    query = select(DocumentVersion).where(
        DocumentVersion.case_id == case.id,
        DocumentVersion.sha256 == sha256,
        DocumentVersion.status != DocumentStatus.REJECTED,
    )
    existing = session.scalar(query)
    if existing is not None:
        label = document_label(existing.agreement.role, existing.kind, existing.version_no)
        raise ConflictError("duplicate_document", f"This file is already in the case as {label}.")


def _is_amendment(upload: Upload) -> bool:
    return upload.kind is VersionKind.AMENDMENT


def _amendment_base(session: Session, agreement: Agreement) -> uuid.UUID:
    """An amendment attaches to the accepted base in force, or to the only base there is."""
    bases = session.scalars(
        select(DocumentVersion)
        .where(
            DocumentVersion.agreement_id == agreement.id,
            DocumentVersion.kind == VersionKind.AGREEMENT,
            DocumentVersion.status != DocumentStatus.REJECTED,
        )
        .order_by(DocumentVersion.version_no.desc())
    ).all()
    replaced = {b.supersedes_id for b in bases if b.status is DocumentStatus.ACCEPTED}
    in_force = [b for b in bases if b.status is DocumentStatus.ACCEPTED and b.id not in replaced]
    if in_force:
        return in_force[0].id
    if len(bases) == 1:
        return bases[0].id
    raise InvalidInputError(
        "base_agreement_missing",
        f"Upload and accept the {agreement.role.value} agreement before its amendment.",
    )


def _next_version(session: Session, agreement: Agreement, kind: VersionKind) -> int:
    query = select(func.coalesce(func.max(DocumentVersion.version_no), 0)).where(
        DocumentVersion.agreement_id == agreement.id, DocumentVersion.kind == kind
    )
    return session.scalars(query).one() + 1


def _screening_flags(
    document: DocumentVersion,
    role: Role,
    paragraphs: list[ExtractedParagraph],
    spans: list[EvidenceSpan],
) -> list[DocumentFlag]:
    flags = [
        DocumentFlag(
            document_id=document.id,
            span_id=spans[finding.paragraph].id,
            code=finding.code,
            message=finding.message,
            origin=Origin.PATTERN,
        )
        for finding in screen([p.text for p in paragraphs])
    ]
    refs = [Paragraph(f"p{p.page}.{p.ordinal}", p.text) for p in paragraphs]
    detected = read_terms(refs).role
    if detected is not None and detected.value is not role:
        span = next(s for s, ref in zip(spans, refs, strict=True) if ref.ref == detected.paragraph)
        flags.append(
            DocumentFlag(
                document_id=document.id,
                span_id=span.id,
                code="role_mismatch",
                message=f"Filed as the {role.value} agreement, but it reads like the "
                f"{detected.value} agreement.",
                origin=Origin.PATTERN,
            )
        )
    return flags
