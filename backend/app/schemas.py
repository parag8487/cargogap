"""API contract. Money and hours are strings so that no client rounds them through a float."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.domain.events import EventType, NorValidity
from app.domain.laytime import AssessmentStatus, ClockBasis, NorTiming, SegmentKind
from app.domain.screening import DeclaredStatus
from app.domain.terms import Applicability, Role, StartRule
from app.domain.versions import VersionKind
from app.extraction.candidates import Hours, Rate
from app.persistence.models import (
    CaseMode,
    DocumentStatus,
    EventSetState,
    EventSource,
    FlagState,
    Origin,
    ReviewStatus,
    RunStatus,
    TermState,
)
from app.text import multi_line, single_line

Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=80),
    AfterValidator(single_line),
]
Reference = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=40),
    AfterValidator(single_line),
]
Reason = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=3, max_length=2000),
    AfterValidator(multi_line),
]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Requests -------------------------------------------------------------------------------


class CaseCreate(Request):
    label: Name
    cargo_ref: Reference
    vessel: Name
    discharge_port: Name
    commodity: Name


class ExtractRequest(Request):
    document_id: uuid.UUID
    method: Literal["pattern", "model"]


class TermValuesInput(Request):
    """Reviewed values. A field left out means the document does not state it."""

    applicability: Applicability | None = None
    cargo_ref: Reference | None = None
    discharge_port: Name | None = None
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] | None = None
    daily_rate: Rate | None = None
    allowed_hours: Hours | None = None
    start_rule: StartRule | None = None
    nor_delay_hours: Hours | None = None
    late_nor_delay_hours: Hours | None = None


class FlagDismissal(Request):
    flag_id: uuid.UUID
    reason: Reason


class TermsReview(Request):
    expected_revision: int
    document_id: uuid.UUID
    #: The proposal or approved reading this review started from. Unchanged values keep its origin.
    based_on_id: uuid.UUID | None = None
    values: TermValuesInput
    evidence: dict[str, uuid.UUID]
    rationale: Reason | None = None
    dismissed_flags: list[FlagDismissal] = Field(default_factory=list)


class VersionReview(Request):
    expected_revision: int
    decision: Literal["accept", "reject"]
    acceptance_span_id: uuid.UUID | None = None
    supersedes_id: uuid.UUID | None = None
    rationale: Reason


class Attestations(Request):
    """What a reviewer vouches for. The model is only valid when all of them hold."""

    nor_validity: NorValidity
    single_full_parcel: bool
    continuous_time: bool
    no_post_disconnection_delay: bool
    basis: Reason


class EventsConfirm(Attestations):
    expected_revision: int


class EventsCreate(Attestations):
    expected_revision: int
    cargo_ref: Reference
    discharge_port: Name
    events: dict[EventType, str]


class CalculateRequest(Request):
    expected_revision: int


class SimulateRequest(Request):
    """Event changes for one scenario. ``null`` removes an event; others stay as confirmed."""

    events: dict[EventType, str | None]


class DecisionCreate(Request):
    expected_revision: int
    assessment_id: uuid.UUID | None
    disposition: Literal[
        ReviewStatus.RISK_ACCEPTED,
        ReviewStatus.CLARIFICATION_REQUESTED,
        ReviewStatus.REFERRED_CONTRACTS,
        ReviewStatus.REFERRED_CLAIMS,
    ]
    rationale: Reason


# --- Views ----------------------------------------------------------------------------------


class BlockerView(View):
    code: str
    message: str
    remedy: str
    role: Role | None
    field: str | None


class EvidenceView(View):
    span_id: uuid.UUID
    document_id: uuid.UUID
    ref: str
    page: int
    text: str
    origin: Origin
    corrected: bool
    #: False when the number or name cannot be seen in the cited words.
    value_in_text: bool


class SpanView(View):
    id: uuid.UUID
    ref: str
    page: int
    text: str
    x0: float
    y0: float
    x1: float
    y1: float


class SnapshotView(View):
    id: uuid.UUID
    sequence_no: int
    origin: Origin
    state: TermState
    values: dict[str, Any]
    evidence: dict[str, EvidenceView]
    rationale: str | None
    reviewed_by: str | None
    reviewed_at: datetime | None
    created_at: datetime


class FlagView(View):
    id: uuid.UUID
    span_id: uuid.UUID | None
    code: str
    message: str
    origin: Origin
    state: FlagState
    resolved_by: str | None
    resolution: str | None


class ExtractionRunView(View):
    id: uuid.UUID
    method: Origin
    status: RunStatus
    model_name: str | None
    schema_version: str
    started_at: datetime
    started_by: str
    elapsed_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    tool_trace: list[dict[str, Any]]
    notes: list[str]
    error_code: str | None
    error_message: str | None


class DocumentView(View):
    id: uuid.UUID
    role: Role
    kind: VersionKind
    version_no: int
    label: str
    status: DocumentStatus
    declared_status: DeclaredStatus
    #: Whether this version currently feeds the calculation.
    operative: bool
    amends_id: uuid.UUID | None
    supersedes_id: uuid.UUID | None
    filename: str
    byte_size: int
    page_count: int
    sha256: str
    uploaded_by: str
    uploaded_at: datetime
    status_by: str | None
    status_at: datetime | None
    status_reason: str | None
    acceptance_span_id: uuid.UUID | None
    suggested_acceptance_span_id: uuid.UUID | None
    flags: list[FlagView]
    approved: SnapshotView | None
    candidate: SnapshotView | None
    last_run: ExtractionRunView | None


class DocumentDetail(DocumentView):
    spans: list[SpanView]
    snapshots: list[SnapshotView]


class OperativeTerm(View):
    value: Any
    document_id: uuid.UUID
    document_label: str
    evidence: EvidenceView | None


class AgreementView(View):
    role: Role
    documents: list[DocumentView]
    operative: dict[str, OperativeTerm]


class PortEventView(View):
    event: EventType
    original_text: str
    occurred_at: datetime
    remark: str | None


class EventSetView(View):
    id: uuid.UUID
    version_no: int
    state: EventSetState
    source: EventSource
    source_name: str | None
    cargo_ref: str
    discharge_port: str
    nor_validity: NorValidity
    single_full_parcel: bool
    continuous_time: bool
    no_post_disconnection_delay: bool
    basis: str | None
    created_by: str
    created_at: datetime
    reviewed_by: str | None
    reviewed_at: datetime | None
    events: list[PortEventView]


class EventsView(View):
    confirmed: EventSetView | None
    proposed: EventSetView | None
    history: list[EventSetView]


class SegmentView(View):
    kind: SegmentKind
    start_at: datetime
    end_at: datetime
    hours: Decimal


class LegView(View):
    role: Role
    applicability: Applicability
    evidence: dict[str, list[uuid.UUID]]
    start_rule: StartRule | None
    nor_timing: NorTiming | None
    delay_hours: Decimal | None
    clock_basis: ClockBasis | None
    start_at: datetime | None
    free_until: datetime | None
    end_at: datetime | None
    elapsed_hours: Decimal | None
    allowed_hours: Decimal | None
    excess_hours: Decimal | None
    daily_rate: Decimal | None
    currency: str | None
    amount: Decimal | None
    segments: list[SegmentView]


class Trace(View):
    """Everything needed to re-perform the calculation by hand."""

    legs: list[LegView]
    events: dict[EventType, datetime | None]
    explanation: list[str]
    #: The sentence of the explanation that names the cause. Results stored without it have none.
    reason: str | None = None
    limitations: list[str]


class AssessmentView(View):
    id: uuid.UUID
    run_no: int
    rule_version: str
    event_set_id: uuid.UUID
    snapshot_ids: list[uuid.UUID]
    currency: str
    outgoing_amount: Decimal
    incoming_amount: Decimal | None
    signed_difference: Decimal
    uncovered_exposure: Decimal
    trace: Trace
    created_by: str
    created_at: datetime
    stale_at: datetime | None
    stale_reason: str | None


class CalculationView(View):
    status: AssessmentStatus
    assessment: AssessmentView | None
    blockers: list[BlockerView]


class ScenarioView(View):
    status: AssessmentStatus
    currency: str
    rule_version: str
    outgoing_amount: Decimal | None
    incoming_amount: Decimal | None
    signed_difference: Decimal | None
    uncovered_exposure: Decimal | None
    #: The same engine run on the confirmed events, or null if those are blocked too.
    baseline_exposure: Decimal | None
    blockers: list[BlockerView]
    trace: Trace


class NarrativeView(View):
    """Model-written prose about a result. Its figures were checked against the engine's."""

    paragraphs: list[str]
    model_name: str
    elapsed_ms: int
    input_tokens: int | None
    output_tokens: int | None
    tool_trace: list[dict[str, Any]]


class AssessmentHistory(View):
    current: AssessmentView | None
    history: list[AssessmentView]


class DecisionView(View):
    id: uuid.UUID
    assessment_id: uuid.UUID | None
    disposition: ReviewStatus
    rationale: str
    decided_by: str
    created_at: datetime


class AuditView(View):
    id: int
    actor: str
    action: str
    summary: str
    reason: str | None
    document_id: uuid.UUID | None
    assessment_id: uuid.UUID | None
    created_at: datetime


class CaseSummary(View):
    id: uuid.UUID
    label: str
    cargo_ref: str
    vessel: str
    discharge_port: str
    commodity: str
    mode: CaseMode
    review_status: ReviewStatus
    revision: int
    created_at: datetime
    updated_at: datetime


class Readiness(View):
    ready: bool
    blockers: list[BlockerView]


class CaseDetail(CaseSummary):
    agreements: list[AgreementView]
    events: EventsView
    readiness: Readiness
    #: The latest run, current or stale.
    assessment: AssessmentView | None
    decisions: list[DecisionView]


class Capabilities(View):
    reviewer: str
    read_only: bool
    live_extraction: bool
    model_name: str | None
    max_upload_bytes: int
    #: In guest mode, how many days work is kept after its last change.
    guest_days: int | None


class Health(View):
    status: Literal["ok"]
    database: Literal["ok"]
    rule_version: str
