"""Case lookup, locking and audit, shared by every operation that changes a case."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.terms import Role
from app.errors import ConflictError, NotFoundError
from app.persistence.models import (
    Agreement,
    AssessmentRun,
    AuditEvent,
    Case,
    CaseMode,
    DocumentVersion,
)
from app.schemas import CaseCreate

from .actor import Actor


def create_case(
    session: Session, actor: Actor, request: CaseCreate, mode: CaseMode = CaseMode.WORKING
) -> Case:
    case = Case(workspace=actor.workspace, mode=mode, **request.model_dump())
    session.add(case)
    try:
        session.flush()
    except IntegrityError as error:
        raise ConflictError(
            "duplicate_case", f"A case named {request.label} already exists."
        ) from error
    session.add_all(Agreement(case_id=case.id, role=role) for role in Role)
    record(session, case, actor, "case_created", f"Created case {case.label}")
    return case


def list_cases(session: Session, actor: Actor) -> list[Case]:
    query = (
        select(Case)
        .where(Case.workspace == actor.workspace)
        .order_by(Case.updated_at.desc(), Case.id)
    )
    return list(session.scalars(query))


def get_case(session: Session, actor: Actor, case_id: uuid.UUID) -> Case:
    """Find a case in the actor's workspace. Anyone else's case looks like a missing one."""
    query = select(Case).where(Case.id == case_id, Case.workspace == actor.workspace)
    case = session.scalar(query)
    if case is None:
        raise NotFoundError("case_not_found", "This case does not exist.")
    return case


def lock_case(session: Session, actor: Actor, case_id: uuid.UUID) -> Case:
    """Take the row lock that serialises changes to one case."""
    query = (
        select(Case)
        .where(Case.id == case_id, Case.workspace == actor.workspace)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    case = session.scalar(query)
    if case is None:
        raise NotFoundError("case_not_found", "This case does not exist.")
    return case


def check_revision(case: Case, expected: int) -> None:
    if case.revision != expected:
        raise ConflictError(
            "stale_revision",
            "This case changed since you opened it. Reload it and check the change first.",
        )


def get_document(session: Session, case: Case, document_id: uuid.UUID) -> DocumentVersion:
    query = select(DocumentVersion).where(
        DocumentVersion.id == document_id, DocumentVersion.case_id == case.id
    )
    document = session.scalar(query)
    if document is None:
        raise NotFoundError("document_not_found", "This case has no such document.")
    return document


def get_assessment(session: Session, case: Case, assessment_id: uuid.UUID) -> AssessmentRun:
    run = session.get(AssessmentRun, assessment_id)
    if run is None or run.case_id != case.id:
        raise NotFoundError("assessment_not_found", "This case has no such stored result.")
    return run


def record(
    session: Session,
    case: Case,
    actor: Actor,
    action: str,
    summary: str,
    *,
    reason: str | None = None,
    document_id: uuid.UUID | None = None,
    assessment_id: uuid.UUID | None = None,
) -> None:
    session.add(
        AuditEvent(
            case_id=case.id,
            actor=actor.name,
            action=action,
            summary=summary,
            reason=reason,
            document_id=document_id,
            assessment_id=assessment_id,
        )
    )
