"""Approve or correct the terms of a document."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.terms import FIELD_LABELS, TERM_FIELDS
from app.errors import ConflictError, InvalidInputError, invalid_fields
from app.persistence.models import (
    DocumentFlag,
    DocumentStatus,
    DocumentVersion,
    EvidenceSpan,
    FlagState,
    Origin,
    TermEvidence,
    TermSnapshot,
    TermState,
)
from app.schemas import FlagDismissal, TermsReview

from .actor import Actor
from .cases import check_revision, get_document, lock_case, record
from .inputs import commit_change, document_label


def approve_terms(
    session: Session, actor: Actor, case_id: uuid.UUID, review: TermsReview
) -> TermSnapshot:
    """Record a reviewer's reading as a new approved snapshot, replacing the previous one."""
    case = lock_case(session, actor, case_id)
    check_revision(case, review.expected_revision)
    document = get_document(session, case, review.document_id)
    if document.status is DocumentStatus.REJECTED:
        raise ConflictError("document_rejected", "This version was rejected.")
    base = _starting_point(session, document, review.based_on_id)
    values = {
        name: value for name in TERM_FIELDS if (value := getattr(review.values, name)) is not None
    }
    _check_evidence(session, document, values, review.evidence)

    proposed = {name: getattr(base, name) for name in TERM_FIELDS} if base else {}
    origins = {item.field: item.origin for item in base.evidence} if base else {}
    unchanged = {name for name, value in values.items() if proposed.get(name) == value}
    corrected = {
        name for name in TERM_FIELDS if proposed.get(name) is not None and name not in unchanged
    }
    if review.rationale is None and (len(unchanged) < len(values) or corrected):
        raise invalid_fields(
            "Say why you changed or entered terms.",
            ("rationale", "Required when a value is entered or corrected by hand."),
        )

    now = datetime.now(UTC)
    previous = session.scalar(
        select(TermSnapshot).where(
            TermSnapshot.document_id == document.id, TermSnapshot.state == TermState.APPROVED
        )
    )
    if previous is not None:
        previous.state = TermState.SUPERSEDED
        session.flush()
    snapshot = TermSnapshot(
        case_id=case.id,
        document_id=document.id,
        sequence_no=next_sequence(session, document),
        origin=base.origin if base and unchanged else Origin.MANUAL,
        state=TermState.APPROVED,
        extraction_run_id=base.extraction_run_id if base else None,
        rationale=review.rationale,
        reviewed_by=actor.name,
        reviewed_at=now,
        **values,
        evidence=[
            TermEvidence(
                field=name,
                span_id=review.evidence[name],
                origin=origins.get(name, Origin.MANUAL) if name in unchanged else Origin.MANUAL,
                corrected=name in corrected,
            )
            for name in values
        ],
    )
    session.add(snapshot)
    _dismiss_flags(session, document, actor, review.dismissed_flags, now)

    label = document_label(document.agreement.role, document.kind, document.version_no)
    changes = ", ".join(FIELD_LABELS[name] for name in TERM_FIELDS if name in corrected)
    record(
        session,
        case,
        actor,
        "terms_approved",
        f"Approved the terms of {label}" + (f", correcting {changes}" if changes else ""),
        reason=review.rationale,
        document_id=document.id,
    )
    for dismissal in review.dismissed_flags:
        record(
            session,
            case,
            actor,
            "flag_dismissed",
            f"Cleared a flag on {label}",
            reason=dismissal.reason,
            document_id=document.id,
        )
    commit_change(session, case, actor, f"The terms of {label} were reviewed again")
    return snapshot


def next_sequence(session: Session, document: DocumentVersion) -> int:
    query = select(func.coalesce(func.max(TermSnapshot.sequence_no), 0)).where(
        TermSnapshot.document_id == document.id
    )
    return session.scalars(query).one() + 1


def _starting_point(
    session: Session, document: DocumentVersion, snapshot_id: uuid.UUID | None
) -> TermSnapshot | None:
    """The reading the reviewer edited: a proposal, or the approved terms being corrected."""
    if snapshot_id is None:
        return None
    snapshot = session.get(TermSnapshot, snapshot_id)
    if (
        snapshot is None
        or snapshot.document_id != document.id
        or snapshot.state is TermState.SUPERSEDED
    ):
        raise InvalidInputError("terms_not_found", "Those terms are no longer available.")
    return snapshot


def _check_evidence(
    session: Session,
    document: DocumentVersion,
    values: dict[str, object],
    evidence: dict[str, uuid.UUID],
) -> None:
    if not values:
        raise invalid_fields(
            "There is nothing to approve.", ("values", "Enter at least one stated term.")
        )
    own_spans = set(
        session.scalars(select(EvidenceSpan.id).where(EvidenceSpan.document_id == document.id))
    )
    problems = [
        (name, f"Cite the paragraph of this document that states the {FIELD_LABELS[name]}.")
        for name in values
        if evidence.get(name) not in own_spans
    ]
    problems += [
        (name, "Evidence was given for a value that is not stated.")
        for name in evidence
        if name not in values
    ]
    if problems:
        raise invalid_fields("Every approved value needs its evidence.", *problems)


def _dismiss_flags(
    session: Session,
    document: DocumentVersion,
    actor: Actor,
    dismissals: list[FlagDismissal],
    now: datetime,
) -> None:
    for dismissal in dismissals:
        flag = session.get(DocumentFlag, dismissal.flag_id)
        if flag is None or flag.document_id != document.id:
            raise InvalidInputError("flag_not_found", "This document has no such flag.")
        if flag.state is FlagState.DISMISSED:
            continue
        flag.state = FlagState.DISMISSED
        flag.resolved_by = actor.name
        flag.resolved_at = now
        flag.resolution = dismissal.reason
