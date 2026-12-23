"""Seed the synthetic golden case through the same services a reviewer uses."""

from __future__ import annotations

import uuid
from pathlib import Path

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.events import NorValidity
from app.domain.terms import Role
from app.domain.versions import VersionKind
from app.integrations.pdf import PdfLimits
from app.integrations.storage import DocumentStore
from app.persistence.models import (
    Case,
    CaseMode,
    DocumentVersion,
    EventSource,
    EvidenceSpan,
    Origin,
)
from app.schemas import (
    CaseCreate,
    EventsConfirm,
    TermsReview,
    TermValuesInput,
    VersionReview,
)

from .actor import Actor
from .assessments import calculate
from .cases import create_case
from .documents import Upload, ingest, review_version
from .events import confirm_events, import_sof
from .terms import approve_terms

LABEL = "CG-001 sample"
_REVIEWER = "Sample fixture"


class _Document(BaseModel):
    file: str
    role: Role
    kind: VersionKind
    accepted: str | None
    terms: dict[str, tuple[str, str]] | None


class _Events(BaseModel):
    file: str
    basis: str


class _Manifest(BaseModel):
    documents: list[_Document]
    events: _Events


def find_sample(session: Session, actor: Actor) -> Case | None:
    """The newest sample case in the workspace."""
    return session.scalars(
        select(Case)
        .where(Case.workspace == actor.workspace, Case.mode == CaseMode.SAMPLE)
        .order_by(Case.created_at.desc())
        .limit(1)
    ).first()


def load_sample(
    session: Session,
    store: DocumentStore,
    limits: PdfLimits,
    max_bytes: int,
    actor: Actor,
    fixtures: Path,
) -> Case:
    """Create a new copy of the sample from the committed PDFs and statement of facts.

    The services commit after every step. Here those commits become savepoints of one transaction,
    so nobody sees a half-built sample and a failure leaves nothing behind.
    """
    saved: list[str] = []
    try:
        return _seed(session, store, limits, max_bytes, actor, fixtures / "golden", saved)
    except BaseException:
        # Documents are stored outside the transaction, so they do not disappear with it.
        for key in saved:
            store.discard(key)
        raise


def _seed(
    session: Session,
    store: DocumentStore,
    limits: PdfLimits,
    max_bytes: int,
    actor: Actor,
    golden: Path,
    saved: list[str],
) -> Case:
    with (
        session.connection().engine.begin() as connection,
        Session(
            connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as steps,
    ):
        case_id = _build(steps, store, limits, max_bytes, actor, golden, saved)
    return session.get_one(Case, case_id)


def _build(
    session: Session,
    store: DocumentStore,
    limits: PdfLimits,
    max_bytes: int,
    actor: Actor,
    golden: Path,
    saved: list[str],
) -> uuid.UUID:
    manifest = _Manifest.model_validate_json((golden / "reviewed-terms.json").read_bytes())
    seeder = Actor(_REVIEWER, actor.workspace)
    # Held until the sample is committed, so two requests cannot choose the same free name.
    session.execute(select(func.pg_advisory_xact_lock(func.hashtext(actor.workspace))))
    case = create_case(
        session,
        seeder,
        CaseCreate(
            label=_free_label(session, actor),
            cargo_ref="CG-001",
            vessel="MT Halden Crest",
            discharge_port="Port Meridian",
            commodity="Crude oil",
        ),
        CaseMode.SAMPLE,
    )
    session.commit()

    for entry in manifest.documents:
        upload = Upload(entry.role, entry.kind, entry.file, (golden / entry.file).read_bytes())
        document = ingest(session, store, limits, max_bytes, seeder, case.id, upload)
        saved.append(document.storage_key)
        if entry.terms is not None and entry.accepted is not None:
            _approve(session, seeder, case, document, entry.terms)
            review = VersionReview(
                expected_revision=case.revision,
                decision="accept",
                acceptance_span_id=_span_quoting(session, document, entry.accepted),
                rationale="The document records acceptance by both parties.",
            )
            review_version(session, seeder, case.id, document.id, entry.kind, review)

    events_file = golden / manifest.events.file
    proposed = import_sof(session, seeder, case.id, events_file.name, events_file.read_bytes())
    proposed.source = EventSource.SAMPLE
    confirm_events(
        session,
        seeder,
        case.id,
        proposed.id,
        EventsConfirm(
            expected_revision=case.revision,
            nor_validity=NorValidity.VALID,
            single_full_parcel=True,
            continuous_time=True,
            no_post_disconnection_delay=True,
            basis=manifest.events.basis,
        ),
    )
    calculate(session, seeder, case.id, case.revision)
    return case.id


def _approve(
    session: Session,
    seeder: Actor,
    case: Case,
    document: DocumentVersion,
    terms: dict[str, tuple[str, str]],
) -> None:
    """Approve canonical terms, marked as pre-reviewed so they never pass for live extraction."""
    snapshot = approve_terms(
        session,
        seeder,
        case.id,
        TermsReview(
            expected_revision=case.revision,
            document_id=document.id,
            values=TermValuesInput.model_validate({k: value for k, (value, _) in terms.items()}),
            evidence={
                field: _span_quoting(session, document, quote)
                for field, (_, quote) in terms.items()
            },
            rationale="Pre-reviewed synthetic fixture.",
        ),
    )
    snapshot.origin = Origin.SAMPLE
    for item in snapshot.evidence:
        item.origin = Origin.SAMPLE
    session.commit()


def _span_quoting(session: Session, document: DocumentVersion, quote: str) -> uuid.UUID:
    spans = session.scalars(select(EvidenceSpan).where(EvidenceSpan.document_id == document.id))
    return next(span.id for span in spans if quote in span.text)


def _free_label(session: Session, actor: Actor) -> str:
    taken = set(session.scalars(select(Case.label).where(Case.workspace == actor.workspace)))
    number = 1
    label = LABEL
    while label in taken:
        number += 1
        label = f"{LABEL} {number}"
    return label
