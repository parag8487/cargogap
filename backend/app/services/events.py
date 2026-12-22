"""Versioned port events: import, manual entry and confirmation."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.events import EVENT_LABELS, EventType, NorValidity, TimestampError, parse_timestamp
from app.errors import NotFoundError, TooLargeError, invalid_fields
from app.integrations.sof import MAX_SOF_BYTES, parse_sof
from app.persistence.models import Case, EventSet, EventSetState, EventSource, PortEvent
from app.schemas import Attestations, EventsConfirm, EventsCreate

from .actor import Actor
from .cases import check_revision, lock_case, record
from .documents import safe_filename
from .inputs import commit_change


def import_sof(
    session: Session, actor: Actor, case_id: uuid.UUID, filename: str, data: bytes
) -> EventSet:
    """Store a statement of facts as a proposal. It has no effect until it is confirmed."""
    if len(data) > MAX_SOF_BYTES:
        raise TooLargeError("file_too_large", "The statement of facts is larger than 256 KB.")
    parsed = parse_sof(filename, data)
    case = lock_case(session, actor, case_id)
    name = safe_filename(filename)
    event_set = EventSet(
        case_id=case.id,
        version_no=_next_version(session, case),
        state=EventSetState.PROPOSED,
        source=EventSource.SOF_JSON if name.lower().endswith(".json") else EventSource.SOF_CSV,
        source_name=name,
        source_sha256=hashlib.sha256(data).hexdigest(),
        cargo_ref=parsed.cargo_ref,
        discharge_port=parsed.discharge_port,
        nor_validity=NorValidity.UNREVIEWED,
        created_by=actor.name,
        events=[
            PortEvent(
                event=entry.event,
                original_text=entry.original_text,
                occurred_at=entry.occurred_at,
                remark=entry.remark,
            )
            for entry in parsed.entries
        ],
    )
    _retire(session, case, EventSetState.PROPOSED)
    session.add(event_set)
    summary = f"Imported port events v{event_set.version_no} from {name}"
    record(session, case, actor, "events_imported", summary)
    commit_change(session, case, actor, summary)
    return event_set


def record_events(
    session: Session, actor: Actor, case_id: uuid.UUID, request: EventsCreate
) -> EventSet:
    """Enter or correct events by hand as a new confirmed version."""
    events = _parse_events(request.events)
    check_sequence({event.event: event.occurred_at for event in events})
    case = lock_case(session, actor, case_id)
    check_revision(case, request.expected_revision)
    event_set = EventSet(
        case_id=case.id,
        version_no=_next_version(session, case),
        state=EventSetState.PROPOSED,
        source=EventSource.MANUAL,
        cargo_ref=request.cargo_ref,
        discharge_port=request.discharge_port,
        nor_validity=NorValidity.UNREVIEWED,
        created_by=actor.name,
        events=events,
    )
    _retire(session, case, EventSetState.PROPOSED)
    session.add(event_set)
    confirm(session, case, actor, event_set, request)
    commit_change(session, case, actor, f"Port events v{event_set.version_no} were confirmed")
    return event_set


def confirm_events(
    session: Session,
    actor: Actor,
    case_id: uuid.UUID,
    event_set_id: uuid.UUID,
    request: EventsConfirm,
) -> EventSet:
    """Confirm an imported proposal together with the assumptions the model needs."""
    case = lock_case(session, actor, case_id)
    check_revision(case, request.expected_revision)
    event_set = session.scalar(
        select(EventSet).where(
            EventSet.id == event_set_id,
            EventSet.case_id == case.id,
            EventSet.state == EventSetState.PROPOSED,
        )
    )
    if event_set is None:
        raise NotFoundError("events_not_found", "There are no such events awaiting confirmation.")
    check_sequence({event.event: event.occurred_at for event in event_set.events})
    confirm(session, case, actor, event_set, request)
    commit_change(session, case, actor, f"Port events v{event_set.version_no} were confirmed")
    return event_set


def confirm(
    session: Session, case: Case, actor: Actor, event_set: EventSet, attestations: Attestations
) -> None:
    """Make a proposed version the confirmed one. The caller owns the transaction."""
    event_set.supersedes_id = _retire(session, case, EventSetState.CONFIRMED)
    event_set.nor_validity = attestations.nor_validity
    event_set.single_full_parcel = attestations.single_full_parcel
    event_set.continuous_time = attestations.continuous_time
    event_set.no_post_disconnection_delay = attestations.no_post_disconnection_delay
    event_set.basis = attestations.basis
    event_set.state = EventSetState.CONFIRMED
    event_set.reviewed_by = actor.name
    event_set.reviewed_at = datetime.now(UTC)
    record(
        session,
        case,
        actor,
        "events_confirmed",
        f"Confirmed port events v{event_set.version_no}",
        reason=attestations.basis,
    )


def check_sequence(times: Mapping[EventType, datetime | None]) -> None:
    """Refuse orders that cannot happen. Unusual but possible orders are left to the engine."""
    problems = []
    commenced = times.get(EventType.DISCHARGE_COMMENCED)
    ended = times.get(EventType.HOSES_DISCONNECTED)
    if commenced and ended and ended <= commenced:
        problems.append((EventType.HOSES_DISCONNECTED.value, "Must be after discharge commenced."))
    opens, closes = times.get(EventType.IDD_START), times.get(EventType.IDD_END)
    if opens and closes and closes <= opens:
        problems.append((EventType.IDD_END.value, "Must be after the window opens."))
    if problems:
        raise invalid_fields("The events are not in a possible order.", *problems)


def parse_event_times(
    events: Mapping[EventType, str | None],
) -> dict[EventType, datetime | None]:
    """Parse client timestamps, reporting every bad field at once."""
    times: dict[EventType, datetime | None] = {}
    problems = []
    for event, text in events.items():
        try:
            times[event] = parse_timestamp(text) if text is not None else None
        except TimestampError as error:
            problems.append((event.value, str(error)))
    if problems:
        names = ", ".join(EVENT_LABELS[EventType(name)] for name, _ in problems)
        raise invalid_fields(f"Check the time for: {names}.", *problems)
    return times


def _parse_events(events: Mapping[EventType, str]) -> list[PortEvent]:
    return [
        PortEvent(event=event, original_text=events[event].strip(), occurred_at=time)
        for event, time in parse_event_times(events).items()
        if time is not None
    ]


def _retire(session: Session, case: Case, state: EventSetState) -> uuid.UUID | None:
    """Supersede the version currently in a state, keeping it for the record."""
    current = session.scalar(
        select(EventSet).where(EventSet.case_id == case.id, EventSet.state == state)
    )
    if current is None:
        return None
    current.state = EventSetState.SUPERSEDED
    session.flush()
    return current.id


def _next_version(session: Session, case: Case) -> int:
    query = select(func.coalesce(func.max(EventSet.version_no), 0)).where(
        EventSet.case_id == case.id
    )
    return session.scalars(query).one() + 1
