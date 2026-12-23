"""Turn stored rows into the engine's inputs, and notice when they change."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.domain.events import EventInputs, EventType
from app.domain.laytime import RULE_VERSION, Assessment, CaseScope, assess
from app.domain.terms import TERM_FIELDS, Role, TermValues
from app.domain.versions import AgreementTerms, VersionKind, VersionTerms, resolve_agreement
from app.persistence.models import (
    Agreement,
    AssessmentInput,
    AssessmentRun,
    Case,
    DocumentStatus,
    DocumentVersion,
    EventSet,
    EventSetState,
    FlagState,
    ReviewStatus,
    TermSnapshot,
    TermState,
)

from .actor import Actor
from .cases import record

_ROLE_NAMES = {
    Role.PURCHASE: "Purchase agreement",
    Role.CHARTER: "Charterparty",
    Role.SALE: "Sales agreement",
}


def document_label(role: Role, kind: VersionKind, version_no: int) -> str:
    name = _ROLE_NAMES[role]
    if kind is VersionKind.AMENDMENT:
        return f"{name} amendment {version_no}"
    return f"{name} v{version_no}"


@dataclass(frozen=True, slots=True)
class CaseInputs:
    """The operative terms and confirmed events of a case at one moment."""

    scope: CaseScope
    agreements: dict[Role, AgreementTerms]
    events: EventInputs | None
    event_set_id: uuid.UUID | None

    def assess(self) -> Assessment:
        return assess(self.scope, self.agreements, self.events)

    @property
    def snapshot_ids(self) -> set[uuid.UUID]:
        return {
            uuid.UUID(snapshot)
            for agreement in self.agreements.values()
            for snapshot in agreement.snapshot_ids
        }


def load_inputs(session: Session, case: Case, *, run: AssessmentRun | None = None) -> CaseInputs:
    """Read a case as it stands, or as it stood for a stored run when one is given."""
    session.flush()
    documents = session.execute(
        select(DocumentVersion, Agreement.role)
        .join(Agreement, Agreement.id == DocumentVersion.agreement_id)
        .where(DocumentVersion.case_id == case.id)
        .order_by(DocumentVersion.uploaded_at, DocumentVersion.version_no)
        .options(selectinload(DocumentVersion.flags))
        .execution_options(populate_existing=True)
    ).all()
    used = {item.snapshot_id for item in run.inputs} if run else set()
    chosen = TermSnapshot.id.in_(used) if run else TermSnapshot.state == TermState.APPROVED
    snapshots = {
        snapshot.document_id: snapshot
        for snapshot in session.scalars(
            select(TermSnapshot)
            .where(TermSnapshot.case_id == case.id, chosen)
            .options(selectinload(TermSnapshot.evidence))
        )
    }
    if run:
        documents = [row for row in documents if row[0].id in snapshots]
    by_role: dict[Role, list[VersionTerms]] = {role: [] for role in Role}
    for document, role in documents:
        terms = _version_terms(document, role, snapshots.get(document.id))
        # A stored run already established which versions were operative and unflagged.
        by_role[role].append(replace(terms, accepted=True, open_flags=()) if run else terms)

    event_set = session.scalar(
        select(EventSet)
        .where(EventSet.case_id == case.id, EventSet.state == EventSetState.CONFIRMED)
        .options(selectinload(EventSet.events))
    )
    return CaseInputs(
        scope=CaseScope(case.cargo_ref, case.discharge_port),
        agreements={role: resolve_agreement(role, versions) for role, versions in by_role.items()},
        events=event_inputs(event_set) if event_set else None,
        event_set_id=event_set.id if event_set else None,
    )


def _version_terms(
    document: DocumentVersion, role: Role, snapshot: TermSnapshot | None
) -> VersionTerms:
    return VersionTerms(
        document_id=str(document.id),
        label=document_label(role, document.kind, document.version_no),
        kind=document.kind,
        accepted=document.status is DocumentStatus.ACCEPTED,
        amends_id=str(document.amends_id) if document.amends_id else None,
        supersedes_id=str(document.supersedes_id) if document.supersedes_id else None,
        snapshot_id=str(snapshot.id) if snapshot else None,
        terms=term_values(snapshot) if snapshot else None,
        evidence={item.field: (str(item.span_id),) for item in snapshot.evidence}
        if snapshot
        else {},
        open_flags=tuple(flag.message for flag in document.flags if flag.state is FlagState.OPEN),
    )


def term_values(snapshot: TermSnapshot) -> TermValues:
    return TermValues(**{name: getattr(snapshot, name) for name in TERM_FIELDS})


def event_inputs(event_set: EventSet) -> EventInputs:
    times = {event.event: event.occurred_at for event in event_set.events}
    return EventInputs(
        cargo_ref=event_set.cargo_ref,
        discharge_port=event_set.discharge_port,
        nor_validity=event_set.nor_validity,
        single_full_parcel=event_set.single_full_parcel,
        continuous_time=event_set.continuous_time,
        no_post_disconnection_delay=event_set.no_post_disconnection_delay,
        **{event.value: times.get(event) for event in EventType},
    )


def current_run(session: Session, case: Case) -> AssessmentRun | None:
    return session.scalar(
        select(AssessmentRun).where(
            AssessmentRun.case_id == case.id, AssessmentRun.stale_at.is_(None)
        )
    )


def run_matches(session: Session, run: AssessmentRun, inputs: CaseInputs) -> bool:
    """Whether a run was produced from exactly these inputs by the present rules."""
    used = set(
        session.scalars(
            select(AssessmentInput.snapshot_id).where(AssessmentInput.assessment_id == run.id)
        )
    )
    return (
        run.rule_version == RULE_VERSION
        and run.event_set_id == inputs.event_set_id
        and used == inputs.snapshot_ids
    )


def commit_change(session: Session, case: Case, actor: Actor, description: str) -> None:
    """Finish a change to a case: bump its revision and retire a result it no longer supports."""
    case.revision += 1
    run = current_run(session, case)
    if run is None and case.review_status is not ReviewStatus.OPEN:
        # The decision was made while the case was blocked, and what blocked it may be gone.
        case.review_status = ReviewStatus.OPEN
        record(session, case, actor, "case_reopened", "The case was reopened", reason=description)
    if run is not None:
        inputs = load_inputs(session, case)
        if not run_matches(session, run, inputs) or inputs.assess().blockers:
            run.stale_at = datetime.now(UTC)
            run.stale_reason = description
            summary = f"Result {run.run_no} is out of date"
            if case.review_status is not ReviewStatus.OPEN:
                case.review_status = ReviewStatus.OPEN
                summary += " and the case was reopened"
            record(
                session,
                case,
                actor,
                "assessment_stale",
                summary,
                reason=description,
                assessment_id=run.id,
            )
    session.commit()
