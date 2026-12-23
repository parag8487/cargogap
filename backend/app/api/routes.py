"""HTTP routes. Each one authenticates, calls a service and returns a typed view."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Header, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import text

from app.config import AuthMode, Settings
from app.domain.laytime import RULE_VERSION
from app.domain.terms import Role
from app.domain.versions import VersionKind
from app.errors import InvalidInputError
from app.integrations.pdf import PdfRejectedError, render_page
from app.integrations.sof import MAX_SOF_BYTES
from app.schemas import (
    AssessmentHistory,
    AuditView,
    CalculateRequest,
    CalculationView,
    Capabilities,
    CaseCreate,
    CaseDetail,
    CaseSummary,
    DecisionCreate,
    DecisionView,
    DocumentDetail,
    EventsConfirm,
    EventsCreate,
    EventSetView,
    ExtractionRunView,
    ExtractRequest,
    Health,
    NarrativeView,
    ScenarioView,
    SimulateRequest,
    SnapshotView,
    TermsReview,
    VersionReview,
)
from app.services import (
    assessments,
    cases,
    documents,
    events,
    export,
    extraction,
    sample,
    terms,
    views,
)

from .deps import (
    ActorDep,
    LimitsDep,
    LiveReaderDep,
    SessionDep,
    SettingsDep,
    StoreDep,
    WriterDep,
    room_for_a_case,
    room_for_a_document,
)

router = APIRouter(prefix="/api")

# Groups in the generated API documentation.
CASES = "Cases"
DOCUMENTS = "Documents"
TERMS = "Terms and versions"
EVENTS = "Port events"
RESULTS = "Results and scenarios"
REVIEW = "Decisions and history"
SYSTEM = "System"

_IMMUTABLE = {"Cache-Control": "private, max-age=86400, immutable"}


def _budget(settings: Settings) -> extraction.ModelBudget:
    return extraction.ModelBudget(settings.llm_runs_per_hour, settings.llm_total_runs_per_hour)


@router.get("/health", tags=[SYSTEM])
def health(session: SessionDep, response: Response) -> Health:
    session.execute(text("SELECT 1"))
    # The front page is on another host, and has to see whether a sleeping demo has woken up.
    response.headers["Access-Control-Allow-Origin"] = "*"
    return Health(status="ok", database="ok", rule_version=RULE_VERSION)


@router.get("/capabilities", tags=[SYSTEM])
def capabilities(settings: SettingsDep, actor: ActorDep) -> Capabilities:
    return Capabilities(
        reviewer=actor.name,
        read_only=settings.read_only,
        live_extraction=settings.llm_configured,
        model_name=settings.llm_model if settings.llm_configured else None,
        max_upload_bytes=settings.max_upload_bytes,
        guest_days=settings.guest_days if settings.auth_mode is AuthMode.GUEST else None,
    )


@router.post(
    "/samples/golden",
    status_code=status.HTTP_201_CREATED,
    tags=[CASES],
    dependencies=[Depends(room_for_a_case)],
)
def load_golden_sample(
    session: SessionDep,
    store: StoreDep,
    limits: LimitsDep,
    settings: SettingsDep,
    actor: WriterDep,
    response: Response,
    fresh: bool = False,
) -> CaseSummary:
    """Open the synthetic sample, creating it if this workspace has none or asks for a new copy."""
    case = None if fresh else sample.find_sample(session, actor)
    if case is not None:
        response.status_code = status.HTTP_200_OK
    else:
        case = sample.load_sample(
            session, store, limits, settings.max_upload_bytes, actor, settings.fixtures_dir
        )
    return CaseSummary.model_validate(case)


@router.get("/samples/golden/amendment", tags=[CASES], response_class=FileResponse)
def golden_amendment(settings: SettingsDep, _: ActorDep) -> FileResponse:
    """The signed amendment that closes the sample's gap, for visitors without the repository."""
    return FileResponse(
        settings.fixtures_dir / "golden" / "sale-amendment-accepted.pdf",
        media_type="application/pdf",
        filename="sale-amendment-accepted.pdf",
    )


@router.post(
    "/cases",
    status_code=status.HTTP_201_CREATED,
    tags=[CASES],
    dependencies=[Depends(room_for_a_case)],
)
def create_case(session: SessionDep, actor: WriterDep, request: CaseCreate) -> CaseSummary:
    case = cases.create_case(session, actor, request)
    session.commit()
    return CaseSummary.model_validate(case)


@router.get("/cases", tags=[CASES])
def list_cases(session: SessionDep, actor: ActorDep) -> list[CaseSummary]:
    return [CaseSummary.model_validate(case) for case in cases.list_cases(session, actor)]


@router.get("/cases/{case_id}", tags=[CASES])
def get_case(session: SessionDep, actor: ActorDep, case_id: uuid.UUID) -> CaseDetail:
    return views.case_detail(session, cases.get_case(session, actor, case_id))


@router.post(
    "/cases/{case_id}/documents",
    status_code=status.HTTP_201_CREATED,
    tags=[DOCUMENTS],
    dependencies=[Depends(room_for_a_document)],
)
def upload_document(
    session: SessionDep,
    store: StoreDep,
    limits: LimitsDep,
    settings: SettingsDep,
    actor: WriterDep,
    case_id: uuid.UUID,
    file: Annotated[UploadFile, File()],
    role: Annotated[Role, Form()],
    kind: Annotated[VersionKind, Form()] = VersionKind.AGREEMENT,
) -> DocumentDetail:
    # One byte past the limit is enough to know the file is too large.
    data = file.file.read(settings.max_upload_bytes + 1)
    upload = documents.Upload(role, kind, file.filename or "", data)
    document = documents.ingest(
        session, store, limits, settings.max_upload_bytes, actor, case_id, upload
    )
    case = cases.get_case(session, actor, case_id)
    return views.document_detail(session, case, document)


@router.get("/cases/{case_id}/documents/{document_id}", tags=[DOCUMENTS])
def get_document(
    session: SessionDep, actor: ActorDep, case_id: uuid.UUID, document_id: uuid.UUID
) -> DocumentDetail:
    case = cases.get_case(session, actor, case_id)
    return views.document_detail(session, case, cases.get_document(session, case, document_id))


@router.get(
    "/cases/{case_id}/documents/{document_id}/file", response_class=Response, tags=[DOCUMENTS]
)
def get_document_file(
    session: SessionDep,
    store: StoreDep,
    actor: ActorDep,
    case_id: uuid.UUID,
    document_id: uuid.UUID,
) -> Response:
    case = cases.get_case(session, actor, case_id)
    document = cases.get_document(session, case, document_id)
    data = store.read(document.storage_key, document.sha256)
    # The stored name can hold any Unicode, so the header carries a generated one.
    disposition = f'attachment; filename="{document.id}.pdf"'
    return Response(
        data, media_type="application/pdf", headers={"Content-Disposition": disposition}
    )


@router.get(
    "/cases/{case_id}/documents/{document_id}/pages/{page}",
    response_class=Response,
    tags=[DOCUMENTS],
)
def get_document_page(
    session: SessionDep,
    store: StoreDep,
    limits: LimitsDep,
    actor: ActorDep,
    case_id: uuid.UUID,
    document_id: uuid.UUID,
    page: int,
) -> Response:
    """Render one page of the original file, so evidence is seen where it was written."""
    case = cases.get_case(session, actor, case_id)
    document = cases.get_document(session, case, document_id)
    data = store.read(document.storage_key, document.sha256)
    try:
        image = render_page(data, page, limits)
    except PdfRejectedError as error:
        raise InvalidInputError(error.code, error.message) from error
    return Response(image, media_type="image/png", headers=_IMMUTABLE)


@router.post("/cases/{case_id}/extract", status_code=status.HTTP_201_CREATED, tags=[TERMS])
def extract_terms(
    session: SessionDep,
    settings: SettingsDep,
    live: LiveReaderDep,
    actor: WriterDep,
    case_id: uuid.UUID,
    request: ExtractRequest,
) -> ExtractionRunView:
    run = extraction.extract(session, actor, case_id, request, live, _budget(settings))
    return ExtractionRunView.model_validate(run)


@router.post("/cases/{case_id}/terms/review", tags=[TERMS])
def review_terms(
    session: SessionDep, actor: WriterDep, case_id: uuid.UUID, request: TermsReview
) -> SnapshotView:
    return views.snapshot_view(terms.approve_terms(session, actor, case_id, request))


def _review_version(
    session: SessionDep,
    actor: WriterDep,
    case_id: uuid.UUID,
    document_id: uuid.UUID,
    kind: VersionKind,
    request: VersionReview,
) -> DocumentDetail:
    document = documents.review_version(session, actor, case_id, document_id, kind, request)
    case = cases.get_case(session, actor, case_id)
    return views.document_detail(session, case, document)


@router.post("/cases/{case_id}/documents/{document_id}/review", tags=[TERMS])
def review_agreement_version(
    session: SessionDep,
    actor: WriterDep,
    case_id: uuid.UUID,
    document_id: uuid.UUID,
    request: VersionReview,
) -> DocumentDetail:
    return _review_version(session, actor, case_id, document_id, VersionKind.AGREEMENT, request)


@router.post("/cases/{case_id}/amendments/{document_id}/review", tags=[TERMS])
def review_amendment(
    session: SessionDep,
    actor: WriterDep,
    case_id: uuid.UUID,
    document_id: uuid.UUID,
    request: VersionReview,
) -> DocumentDetail:
    return _review_version(session, actor, case_id, document_id, VersionKind.AMENDMENT, request)


@router.post("/cases/{case_id}/events", status_code=status.HTTP_201_CREATED, tags=[EVENTS])
def create_events(
    session: SessionDep, actor: WriterDep, case_id: uuid.UUID, request: EventsCreate
) -> EventSetView:
    return views.event_set_view(events.record_events(session, actor, case_id, request))


@router.post("/cases/{case_id}/events/import", status_code=status.HTTP_201_CREATED, tags=[EVENTS])
def import_events(
    session: SessionDep, actor: WriterDep, case_id: uuid.UUID, file: Annotated[UploadFile, File()]
) -> EventSetView:
    data = file.file.read(MAX_SOF_BYTES + 1)
    return views.event_set_view(
        events.import_sof(session, actor, case_id, file.filename or "", data)
    )


@router.post("/cases/{case_id}/events/{event_set_id}/confirm", tags=[EVENTS])
def confirm_events(
    session: SessionDep,
    actor: WriterDep,
    case_id: uuid.UUID,
    event_set_id: uuid.UUID,
    request: EventsConfirm,
) -> EventSetView:
    return views.event_set_view(
        events.confirm_events(session, actor, case_id, event_set_id, request)
    )


@router.post("/cases/{case_id}/calculate", tags=[RESULTS])
def calculate(
    session: SessionDep,
    actor: WriterDep,
    case_id: uuid.UUID,
    request: CalculateRequest,
    idempotency_key: Annotated[str | None, Header(max_length=80)] = None,
) -> CalculationView:
    return assessments.calculate(
        session, actor, case_id, request.expected_revision, idempotency_key
    )


@router.post("/cases/{case_id}/simulate", tags=[RESULTS])
def simulate(
    session: SessionDep, actor: ActorDep, case_id: uuid.UUID, request: SimulateRequest
) -> ScenarioView:
    return assessments.simulate(session, actor, case_id, request)


@router.post("/cases/{case_id}/explain", tags=[RESULTS])
def explain_result(
    session: SessionDep,
    settings: SettingsDep,
    live: LiveReaderDep,
    actor: WriterDep,
    case_id: uuid.UUID,
) -> NarrativeView:
    """Have the configured model describe the current result in prose."""
    return extraction.explain_result(session, actor, case_id, live, _budget(settings))


@router.get("/cases/{case_id}/assessment", tags=[RESULTS])
def get_assessment(session: SessionDep, actor: ActorDep, case_id: uuid.UUID) -> AssessmentHistory:
    return views.assessment_history(session, cases.get_case(session, actor, case_id))


@router.get(
    "/cases/{case_id}/assessments/{assessment_id}/export", response_class=Response, tags=[RESULTS]
)
def export_assessment(
    session: SessionDep,
    actor: ActorDep,
    case_id: uuid.UUID,
    assessment_id: uuid.UUID,
    format: Literal["csv", "json"] = "csv",
) -> Response:
    """Download a stored result, current or superseded, as a statement."""
    case = cases.get_case(session, actor, case_id)
    run = cases.get_assessment(session, case, assessment_id)
    if format == "csv":
        body, media_type = export.statement_csv(case, run), "text/csv; charset=utf-8"
    else:
        body = assessments.assessment_view(run).model_dump_json()
        media_type = "application/json"
    disposition = f'attachment; filename="cargogap-result-{run.run_no}.{format}"'
    return Response(body, media_type=media_type, headers={"Content-Disposition": disposition})


@router.post("/cases/{case_id}/decisions", status_code=status.HTTP_201_CREATED, tags=[REVIEW])
def create_decision(
    session: SessionDep, actor: WriterDep, case_id: uuid.UUID, request: DecisionCreate
) -> DecisionView:
    return DecisionView.model_validate(assessments.decide(session, actor, case_id, request))


@router.get("/cases/{case_id}/audit", tags=[REVIEW])
def get_audit(session: SessionDep, actor: ActorDep, case_id: uuid.UUID) -> list[AuditView]:
    return views.audit_trail(session, cases.get_case(session, actor, case_id))
