"""Request-scoped dependencies."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.config import AuthMode, Settings
from app.errors import ForbiddenError
from app.integrations.pdf import PdfLimits
from app.integrations.storage import DocumentStore
from app.services.actor import Actor, authenticate
from app.services.extraction import LiveReader
from app.services.guests import COOKIE, check_case_room, check_storage, guest


def _settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def _session(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


def _store(request: Request) -> DocumentStore:
    store: DocumentStore = request.app.state.store
    return store


def _live_reader(request: Request) -> LiveReader | None:
    reader: LiveReader | None = request.app.state.live_reader
    return reader


SettingsDep = Annotated[Settings, Depends(_settings)]
SessionDep = Annotated[Session, Depends(_session)]
StoreDep = Annotated[DocumentStore, Depends(_store)]
LiveReaderDep = Annotated[LiveReader | None, Depends(_live_reader)]


def _limits(settings: SettingsDep) -> PdfLimits:
    return PdfLimits(settings.max_pdf_pages, settings.pdf_timeout_seconds)


def _actor(
    request: Request, settings: SettingsDep, authorization: Annotated[str | None, Header()] = None
) -> Actor:
    if settings.auth_mode is AuthMode.GUEST:
        return guest(request.cookies.get(COOKIE))
    return authenticate(settings, authorization)


ActorDep = Annotated[Actor, Depends(_actor)]


def _writer(settings: SettingsDep, actor: ActorDep) -> Actor:
    if settings.read_only:
        raise ForbiddenError(
            "read_only", "This is a read-only sample. Scenarios still work; changes do not."
        )
    return actor


LimitsDep = Annotated[PdfLimits, Depends(_limits)]
WriterDep = Annotated[Actor, Depends(_writer)]


def room_for_a_case(settings: SettingsDep, session: SessionDep, actor: ActorDep) -> None:
    if settings.auth_mode is AuthMode.GUEST:
        check_case_room(session, actor, settings)


def room_for_a_document(
    request: Request, settings: SettingsDep, session: SessionDep, actor: ActorDep
) -> None:
    if settings.auth_mode is AuthMode.GUEST:
        check_storage(session, actor, settings, int(request.headers.get("content-length", 0)))
