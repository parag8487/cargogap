"""Guest mode: every browser gets its own private workspace on a public address.

The browser holds a random secret in a cookie. The workspace name is a hash of it, so neither the
database nor a log entry can be used to open somebody's work.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ForbiddenError, RateLimitedError
from app.integrations.storage import DocumentStore
from app.persistence.models import (
    AssessmentRun,
    AuditEvent,
    Case,
    DocumentVersion,
    ReviewDecision,
    TermSnapshot,
)

from .actor import Actor

COOKIE = "cargogap_guest"
_PREFIX = "guest-"
_SECRET = re.compile(r"[A-Za-z0-9_-]{32}")


def new_secret() -> str:
    return secrets.token_urlsafe(24)


def is_secret(cookie: str | None) -> bool:
    return cookie is not None and _SECRET.fullmatch(cookie) is not None


def guest(cookie: str | None) -> Actor:
    if cookie is None or not is_secret(cookie):
        raise ForbiddenError(
            "guest_cookie_missing",
            "This demo keeps your work private with a cookie. Allow cookies for this site, then "
            "reload the page.",
        )
    return Actor("Guest reviewer", _PREFIX + hashlib.sha256(cookie.encode()).hexdigest()[:40])


def check_case_room(session: Session, actor: Actor, settings: Settings) -> None:
    """Refuse another case once this guest has enough of them."""
    held = select(func.count()).select_from(Case).where(Case.workspace == actor.workspace)
    if (session.scalar(held) or 0) >= settings.guest_max_cases:
        raise RateLimitedError(
            "guest_case_limit",
            f"This demo keeps up to {settings.guest_max_cases} cases for each visitor.",
        )
    check_storage(session, actor, settings, 0)


def check_storage(session: Session, actor: Actor, settings: Settings, incoming: int) -> None:
    """Refuse a document before one guest, or all of them together, fill the database."""
    stored = (
        select(func.coalesce(func.sum(DocumentVersion.byte_size), 0))
        .join(Case, Case.id == DocumentVersion.case_id)
        .where(Case.workspace.startswith(_PREFIX))
    )
    own = session.scalar(stored.where(Case.workspace == actor.workspace)) or 0
    if own + incoming > settings.guest_max_bytes:
        raise RateLimitedError(
            "guest_storage_full", "This demo has no room for more documents from this visitor."
        )
    if (session.scalar(stored) or 0) + incoming > settings.all_guests_max_bytes:
        raise RateLimitedError(
            "demo_storage_full", "This demo is full for now. Older work is deleted every day."
        )


def purge_guests(session: Session, store: DocumentStore, keep_days: int) -> int:
    """Delete guest cases that nobody has changed for a while, and their documents."""
    abandoned = select(Case.id).where(
        Case.workspace.startswith(_PREFIX),
        Case.updated_at < datetime.now(UTC) - timedelta(days=keep_days),
    )
    keys = session.scalars(
        select(DocumentVersion.storage_key).where(DocumentVersion.case_id.in_(abandoned))
    ).all()
    # These rows refer to rows that go with the case, so they have to go first.
    for model in (AuditEvent, ReviewDecision, AssessmentRun, TermSnapshot):
        session.execute(delete(model).where(model.case_id.in_(abandoned)))
    cases = session.scalars(delete(Case).where(Case.id.in_(abandoned)).returning(Case.id)).all()
    session.commit()
    for key in keys:
        store.discard(key)
    return len(cases)
