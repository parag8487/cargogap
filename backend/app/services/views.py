"""Assemble read models for the interface."""

from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.orm import Session, selectinload

from app.domain.screening import acceptance_paragraph
from app.domain.terms import TERM_FIELDS, Role
from app.extraction.candidates import value_appears_in
from app.persistence.models import (
    AssessmentRun,
    AuditEvent,
    Case,
    DocumentVersion,
    EventSet,
    EventSetState,
    ExtractionRun,
    ReviewDecision,
    TermEvidence,
    TermSnapshot,
    TermState,
)
from app.schemas import (
    AgreementView,
    AssessmentHistory,
    AuditView,
    CaseDetail,
    CaseSummary,
    DecisionView,
    DocumentDetail,
    DocumentView,
    EventSetView,
    EventsView,
    EvidenceView,
    ExtractionRunView,
    FlagView,
    OperativeTerm,
    Readiness,
    SnapshotView,
    SpanView,
)

from .assessments import assessment_view, blocker_views
from .inputs import CaseInputs, document_label, load_inputs

_AUDIT_LIMIT = 200


def case_detail(session: Session, case: Case) -> CaseDetail:
    inputs = load_inputs(session, case)
    result = inputs.assess()
    documents = _document_views(session, case, inputs)
    runs = _runs(session, case)
    decisions = session.scalars(
        select(ReviewDecision)
        .where(ReviewDecision.case_id == case.id)
        .order_by(ReviewDecision.created_at.desc())
    )
    return CaseDetail(
        **CaseSummary.model_validate(case).model_dump(),
        agreements=[
            AgreementView(
                role=role,
                documents=[document for document in documents if document.role is role],
                operative=_operative_terms(inputs, role, documents),
            )
            for role in Role
        ],
        events=_events_view(session, case),
        readiness=Readiness(ready=not result.blockers, blockers=blocker_views(result)),
        assessment=assessment_view(runs[0]) if runs else None,
        decisions=[DecisionView.model_validate(decision) for decision in decisions],
    )


def document_detail(session: Session, case: Case, document: DocumentVersion) -> DocumentDetail:
    inputs = load_inputs(session, case)
    summary = next(v for v in _document_views(session, case, inputs) if v.id == document.id)
    snapshots = session.scalars(
        _snapshot_query()
        .where(TermSnapshot.document_id == document.id)
        .order_by(TermSnapshot.sequence_no.desc())
    )
    return DocumentDetail(
        **dict(summary),
        spans=[SpanView.model_validate(span) for span in document.spans],
        snapshots=[snapshot_view(snapshot) for snapshot in snapshots],
    )


def assessment_history(session: Session, case: Case) -> AssessmentHistory:
    views = [assessment_view(run) for run in _runs(session, case)]
    current = next((view for view in views if view.stale_at is None), None)
    return AssessmentHistory(current=current, history=views)


def audit_trail(session: Session, case: Case) -> list[AuditView]:
    query = (
        select(AuditEvent)
        .where(AuditEvent.case_id == case.id)
        .order_by(AuditEvent.id.desc())
        .limit(_AUDIT_LIMIT)
    )
    return [AuditView.model_validate(event) for event in session.scalars(query)]


def snapshot_view(snapshot: TermSnapshot) -> SnapshotView:
    values = {name: getattr(snapshot, name) for name in TERM_FIELDS}
    return SnapshotView(
        **{
            name: getattr(snapshot, name)
            for name in SnapshotView.model_fields
            if name not in ("values", "evidence")
        },
        values=values,
        evidence={
            item.field: _evidence_view(item, values[item.field]) for item in snapshot.evidence
        },
    )


def event_set_view(event_set: EventSet) -> EventSetView:
    return EventSetView.model_validate(event_set)


def _document_views(session: Session, case: Case, inputs: CaseInputs) -> list[DocumentView]:
    documents = session.scalars(
        select(DocumentVersion)
        .where(DocumentVersion.case_id == case.id)
        .order_by(DocumentVersion.uploaded_at, DocumentVersion.kind, DocumentVersion.version_no)
        .options(
            selectinload(DocumentVersion.agreement),
            selectinload(DocumentVersion.flags),
            selectinload(DocumentVersion.spans),
        )
    ).all()
    snapshots: dict[UUID, list[TermSnapshot]] = defaultdict(list)
    for snapshot in session.scalars(
        _snapshot_query()
        .where(TermSnapshot.case_id == case.id, TermSnapshot.state != TermState.SUPERSEDED)
        .order_by(TermSnapshot.sequence_no.desc())
    ):
        snapshots[snapshot.document_id].append(snapshot)
    last_runs = {
        run.document_id: run
        for run in session.scalars(
            select(ExtractionRun)
            .where(ExtractionRun.case_id == case.id)
            .order_by(ExtractionRun.started_at)
        )
    }
    operative = {
        document_id
        for agreement in inputs.agreements.values()
        for document_id in agreement.document_ids
    }
    return [
        _document_view(
            document,
            snapshots[document.id],
            last_runs.get(document.id),
            operative=str(document.id) in operative,
        )
        for document in documents
    ]


def _document_view(
    document: DocumentVersion,
    snapshots: list[TermSnapshot],
    run: ExtractionRun | None,
    *,
    operative: bool,
) -> DocumentView:
    approved = next((s for s in snapshots if s.state is TermState.APPROVED), None)
    # Snapshots arrive newest first. A proposal older than the approved reading has been dealt with.
    newest = snapshots[0] if snapshots else None
    candidate = newest if newest and newest.state is TermState.CANDIDATE else None
    acceptance = acceptance_paragraph([span.text for span in document.spans])
    role = document.agreement.role
    computed = {
        "role": role,
        "label": document_label(role, document.kind, document.version_no),
        "operative": operative,
        "suggested_acceptance_span_id": (
            document.spans[acceptance].id if acceptance is not None else None
        ),
        "flags": [FlagView.model_validate(flag) for flag in document.flags],
        "approved": snapshot_view(approved) if approved else None,
        "candidate": snapshot_view(candidate) if candidate else None,
        "last_run": ExtractionRunView.model_validate(run) if run else None,
    }
    stored = {
        name: getattr(document, name) for name in DocumentView.model_fields if name not in computed
    }
    return DocumentView(**stored, **computed)


def _operative_terms(
    inputs: CaseInputs, role: Role, documents: list[DocumentView]
) -> dict[str, OperativeTerm]:
    by_id = {str(document.id): document for document in documents}
    terms = {}
    for name, source in inputs.agreements[role].sources.items():
        document = by_id[source.document_id]
        terms[name] = OperativeTerm(
            value=getattr(inputs.agreements[role].terms, name),
            document_id=document.id,
            document_label=document.label,
            evidence=document.approved.evidence.get(name) if document.approved else None,
        )
    return terms


def _events_view(session: Session, case: Case) -> EventsView:
    history = [
        event_set_view(event_set)
        for event_set in session.scalars(
            select(EventSet)
            .where(EventSet.case_id == case.id)
            .order_by(EventSet.version_no.desc())
            .options(selectinload(EventSet.events))
        )
    ]
    by_state = {view.state: view for view in reversed(history)}
    return EventsView(
        confirmed=by_state.get(EventSetState.CONFIRMED),
        proposed=by_state.get(EventSetState.PROPOSED),
        history=history,
    )


def _evidence_view(item: TermEvidence, value: object) -> EvidenceView:
    return EvidenceView(
        span_id=item.span_id,
        document_id=item.span.document_id,
        ref=item.span.ref,
        page=item.span.page,
        text=item.span.text,
        origin=item.origin,
        corrected=item.corrected,
        value_in_text=value_appears_in(value, item.span.text),
    )


def _snapshot_query() -> Select[TermSnapshot]:
    return select(TermSnapshot).options(
        selectinload(TermSnapshot.evidence).selectinload(TermEvidence.span)
    )


def _runs(session: Session, case: Case) -> list[AssessmentRun]:
    return list(
        session.scalars(
            select(AssessmentRun)
            .where(AssessmentRun.case_id == case.id)
            .order_by(AssessmentRun.run_no.desc())
            .options(selectinload(AssessmentRun.inputs))
        )
    )
