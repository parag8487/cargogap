"""Application factory."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from functools import cached_property
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from starlette.background import BackgroundTask
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.routes import router
from app.config import AuthMode, Settings, get_settings
from app.errors import AppError, FieldProblem
from app.integrations.pdf import PdfLimits, PdfRejectedError, extract_paragraphs, render_page
from app.integrations.storage import DocumentStore, StorageError, open_store
from app.logs import configure_logging
from app.persistence.models import DocumentVersion
from app.persistence.session import SessionFactory, build_engine, build_session_factory
from app.schemas import AssessmentView, NarrativeView
from app.services.actor import Actor, parse_tokens
from app.services.extraction import LiveReader, Reading
from app.services.guests import COOKIE, is_secret, new_secret, purge_guests
from app.services.restart import settle

logger = logging.getLogger("cargogap.http")

_SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' blob: data:; style-src 'self'; "
        "style-src-attr 'unsafe-inline'; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
#: Room for the multipart fields that travel with a file.
_FORM_OVERHEAD_BYTES = 64 * 1024
_GUEST_COOKIE_SECONDS = 90 * 24 * 60 * 60
#: Shorter than the ten quiet minutes after which a free host puts a database to sleep.
_TIDY_SECONDS = 4 * 60


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging()
    if settings.auth_mode is AuthMode.TOKEN:
        parse_tokens(settings.access_tokens.get_secret_value())
    engine = build_engine(settings.database_url, pool=settings.database_pool)
    sessions = build_session_factory(engine)
    store = open_store(settings, engine)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await run_in_threadpool(_settle, sessions)
        # Work in threads cannot be cancelled, so it is asked to stop and then waited for.
        stopping = asyncio.Event()
        background = []
        if settings.auth_mode is AuthMode.GUEST:
            await run_in_threadpool(_purge, sessions, store, settings)
            background.append(_read_sample_ahead(settings, stopping))
            if settings.database_pool:
                background.append(_tidy_regularly(sessions, store, settings, stopping))
        running = asyncio.gather(*background)
        yield
        stopping.set()
        await running
        engine.dispose()

    app = FastAPI(
        title="CargoGap API",
        version="0.1.0",
        description="Compare discharge demurrage across the agreements for one oil cargo.",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.session_factory = sessions
    app.state.store = store
    app.state.live_reader = _live_reader(settings, app.state.session_factory)

    app.middleware("http")(_guard_and_log)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=[host.strip() for host in settings.allowed_hosts.split(",")],
    )
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(StorageError, _handle_storage_error)
    app.add_exception_handler(OperationalError, _handle_database_error)
    app.add_exception_handler(Exception, _handle_unexpected_error)
    app.include_router(router)
    _serve_frontend(app, settings)
    return app


class _LateReader:
    """The live model reader, built when it is first used.

    The provider SDKs take seconds to import. A server that starts for a visitor who only wants to
    see the sample must not make them wait for that.
    """

    def __init__(self, settings: Settings, model_name: str, sessions: SessionFactory) -> None:
        self.model_name = model_name
        self._settings = settings
        self._sessions = sessions

    @cached_property
    def _reader(self) -> LiveReader:
        from app.extraction.agent import AgentLimits, AgentReader
        from app.extraction.models import model_factory

        settings = self._settings
        build_model = model_factory(settings)
        if build_model is None:
            raise RuntimeError("no model is configured")
        limits = AgentLimits(
            settings.llm_timeout_seconds, settings.llm_max_requests, settings.llm_max_total_tokens
        )
        return AgentReader(build_model, self.model_name, self._sessions, limits)

    def read(self, actor: Actor, case_id: uuid.UUID, document: DocumentVersion) -> Reading:
        return self._reader.read(actor, case_id, document)

    def narrate(
        self, actor: Actor, case_id: uuid.UUID, assessment: AssessmentView
    ) -> NarrativeView:
        return self._reader.narrate(actor, case_id, assessment)


def _live_reader(settings: Settings, sessions: SessionFactory) -> LiveReader | None:
    if not (settings.llm_configured and settings.llm_model):
        return None
    return _LateReader(settings, settings.llm_model, sessions)


class _Assets(StaticFiles):
    """Built files. Their names change with their content, so a browser may keep them for good."""

    def file_response(self, *args: Any, **options: Any) -> Response:
        response = super().file_response(*args, **options)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def _serve_frontend(app: FastAPI, settings: Settings) -> None:
    """Serve the built interface from the same origin, when it has been built."""
    index = settings.frontend_dir / "index.html"
    if not index.is_file():
        return
    assets = _Assets(directory=settings.frontend_dir / "assets")
    app.mount("/assets", GZipMiddleware(assets), name="assets")

    @app.get("/", include_in_schema=False)
    def interface(request: Request) -> FileResponse:
        page = FileResponse(index, headers={"Cache-Control": "no-cache"})
        if settings.auth_mode is AuthMode.GUEST and not is_secret(request.cookies.get(COOKIE)):
            https = "https" in (request.url.scheme, request.headers.get("x-forwarded-proto"))
            page.set_cookie(
                COOKIE, new_secret(), max_age=_GUEST_COOKIE_SECONDS, httponly=True, secure=https
            )
            # New visitors are the reason the database grows, so they also trigger the cleaning.
            page.background = BackgroundTask(
                _purge, app.state.session_factory, app.state.store, settings
            )
        return page

    @app.get("/favicon.svg", include_in_schema=False)
    def favicon() -> FileResponse:
        return FileResponse(settings.frontend_dir / "favicon.svg")


def _settle(sessions: SessionFactory) -> None:
    with sessions() as session:
        settle(session)


def _purge(sessions: SessionFactory, store: DocumentStore, settings: Settings) -> None:
    with sessions() as session:
        deleted = purge_guests(session, store, settings.guest_days)
    if deleted:
        logger.info("guest cases deleted", extra={"deleted": deleted})


async def _tidy_regularly(
    sessions: SessionFactory, store: DocumentStore, settings: Settings, stopping: asyncio.Event
) -> None:
    """Delete abandoned guest work while nobody visits.

    The query also keeps a database awake that would otherwise sleep when idle, so that the next
    visitor does not wait for it. Without a pool the server is meant to sleep, and this never runs.
    """
    while True:
        with suppress(TimeoutError):
            await asyncio.wait_for(stopping.wait(), _TIDY_SECONDS)
        if stopping.is_set():
            return
        try:
            await run_in_threadpool(_purge, sessions, store, settings)
        except SQLAlchemyError as error:
            logger.warning("guest cases not tidied", extra={"error_code": type(error).__name__})


async def _read_sample_ahead(settings: Settings, stopping: asyncio.Event) -> None:
    """Read the sample's files while the first visitor still looks at the start page.

    A public demo sleeps when nobody uses it, and reading a file on a server that has just woken up
    takes seconds. The answers are kept by the PDF module.
    """
    limits = PdfLimits(settings.max_pdf_pages, settings.pdf_timeout_seconds)
    paths = sorted((settings.fixtures_dir / "golden").glob("*.pdf"))
    try:
        files = [path.read_bytes() for path in paths]
        for data in files:
            if not stopping.is_set():
                await run_in_threadpool(extract_paragraphs, data, limits)
        for data in files:
            if not stopping.is_set():
                await run_in_threadpool(render_page, data, 1, limits)
    except (OSError, PdfRejectedError) as error:
        logger.warning("sample not read ahead", extra={"error_code": type(error).__name__})


async def _guard_and_log(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Refuse unsafe writes early, add security headers and log the outcome."""
    request_id = uuid.uuid4().hex[:12]
    started = time.perf_counter()
    refusal = None if request.method in _SAFE_METHODS else _refuse_write(request)
    response = refusal or await call_next(request)
    if not request.url.path.startswith("/api/docs"):
        for name, value in _SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
    response.headers["X-Request-Id"] = request_id
    logger.info(
        "request",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "elapsed_ms": round((time.perf_counter() - started) * 1000),
            "request_id": request_id,
        },
    )
    return response


def _refuse_write(request: Request) -> Response | None:
    """Turn away cross-site and oversized writes using only their headers."""
    site = request.headers.get("sec-fetch-site", "same-origin")
    if site not in ("same-origin", "none"):
        return error_response(
            403, "cross_site_request", "Requests from other sites are not accepted."
        )
    length = request.headers.get("content-length", "")
    if "transfer-encoding" in request.headers or (length and not length.isdigit()):
        return error_response(411, "length_required", "Send the size of the request body.")
    settings: Settings = request.app.state.settings
    if length and int(length) > settings.max_upload_bytes + _FORM_OVERHEAD_BYTES:
        return error_response(413, "file_too_large", "The request is larger than the limit.")
    return None


def error_response(
    status: int, code: str, message: str, fields: tuple[FieldProblem, ...] = ()
) -> JSONResponse:
    details = [{"field": problem.field, "message": problem.message} for problem in fields]
    return JSONResponse(
        {"error": {"code": code, "message": message, "fields": details}}, status_code=status
    )


async def _handle_app_error(_: Request, error: Exception) -> JSONResponse:
    if not isinstance(error, AppError):
        raise error
    return error_response(error.status, error.code, error.message, error.fields)


async def _handle_validation_error(_: Request, error: Exception) -> JSONResponse:
    if not isinstance(error, RequestValidationError):
        raise error
    if any(item["loc"] and item["loc"][0] == "path" for item in error.errors()):
        return error_response(404, "not_found", "There is nothing at this address.")
    fields = tuple(
        FieldProblem(
            str(item["loc"][-1]) if item["loc"] else "request",
            item["msg"].removeprefix("Value error, "),
        )
        for item in error.errors()
    )
    return error_response(422, "invalid_input", "Some values are not valid.", fields)


async def _handle_storage_error(_: Request, error: Exception) -> JSONResponse:
    logger.error("storage failure", extra={"error_code": "storage"}, exc_info=error)
    return error_response(
        500, "document_unavailable", "The stored document is missing or was altered."
    )


async def _handle_database_error(_: Request, error: Exception) -> JSONResponse:
    logger.error("database failure", extra={"error_code": "database"}, exc_info=error)
    return error_response(
        503, "database_unavailable", "The database is not answering. Try again in a moment."
    )


async def _handle_unexpected_error(_: Request, error: Exception) -> JSONResponse:
    """Keep the error format for a defect. The server still logs the traceback."""
    logger.error("unexpected failure", extra={"error_code": "internal_error"}, exc_info=error)
    return error_response(
        500, "internal_error", "Something went wrong on the server. The problem was logged."
    )
