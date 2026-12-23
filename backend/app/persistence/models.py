"""Relational schema. Rows that evidence a decision are inserted once and never rewritten."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.domain.events import EventType, NorValidity
from app.domain.screening import DeclaredStatus
from app.domain.terms import Applicability, Role, StartRule
from app.domain.versions import VersionKind


class CaseMode(StrEnum):
    #: Synthetic documents with terms that were reviewed before they were seeded.
    SAMPLE = "sample"
    WORKING = "working"


class ReviewStatus(StrEnum):
    OPEN = "open"
    RISK_ACCEPTED = "risk_accepted"
    CLARIFICATION_REQUESTED = "clarification_requested"
    REFERRED_CONTRACTS = "referred_contracts"
    REFERRED_CLAIMS = "referred_claims"


class DocumentStatus(StrEnum):
    DRAFT = "draft"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class Origin(StrEnum):
    SAMPLE = "sample"
    MANUAL = "manual"
    PATTERN = "pattern"
    MODEL = "model"


class TermState(StrEnum):
    CANDIDATE = "candidate"
    APPROVED = "approved"
    SUPERSEDED = "superseded"


class FlagState(StrEnum):
    OPEN = "open"
    DISMISSED = "dismissed"


class EventSetState(StrEnum):
    PROPOSED = "proposed"
    CONFIRMED = "confirmed"
    SUPERSEDED = "superseded"


class EventSource(StrEnum):
    SAMPLE = "sample"
    SOF_CSV = "sof_csv"
    SOF_JSON = "sof_json"
    MANUAL = "manual"


class RunStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


def _enum(kind: type[StrEnum], name: str) -> Enum:
    """Store enum values as text with a CHECK, so adding one needs no type migration."""
    return Enum(
        kind,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=40,
        values_callable=lambda members: [member.value for member in members],
    )


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (UniqueConstraint("workspace", "label"),)

    id: Mapped[uuid.UUID] = _pk()
    workspace: Mapped[str] = mapped_column(String(80))
    label: Mapped[str] = mapped_column(String(80))
    cargo_ref: Mapped[str] = mapped_column(String(40))
    vessel: Mapped[str] = mapped_column(String(80))
    discharge_port: Mapped[str] = mapped_column(String(80))
    commodity: Mapped[str] = mapped_column(String(80))
    mode: Mapped[CaseMode] = mapped_column(_enum(CaseMode, "mode"))
    review_status: Mapped[ReviewStatus] = mapped_column(
        _enum(ReviewStatus, "review_status"), default=ReviewStatus.OPEN
    )
    #: Optimistic lock. Every change to the case, its documents or events increments it.
    revision: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Agreement(Base):
    __tablename__ = "agreements"
    __table_args__ = (UniqueConstraint("case_id", "role"), UniqueConstraint("id", "case_id"))

    id: Mapped[uuid.UUID] = _pk()
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    role: Mapped[Role] = mapped_column(_enum(Role, "role"))


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        # The composite key makes it impossible to file a document under another case's agreement.
        ForeignKeyConstraint(
            ["agreement_id", "case_id"], ["agreements.id", "agreements.case_id"], ondelete="CASCADE"
        ),
        UniqueConstraint("id", "case_id"),
        # A rejected file may be filed again, for example under another base agreement.
        Index(
            "uq_document_versions_live_file",
            "case_id",
            "sha256",
            unique=True,
            postgresql_where=text("status <> 'rejected'"),
        ),
        UniqueConstraint("agreement_id", "kind", "version_no"),
        CheckConstraint("(kind = 'amendment') = (amends_id IS NOT NULL)", name="amendment_target"),
        Index("ix_document_versions_operative", "agreement_id", "status"),
    )

    id: Mapped[uuid.UUID] = _pk()
    case_id: Mapped[uuid.UUID] = mapped_column()
    agreement_id: Mapped[uuid.UUID] = mapped_column()
    kind: Mapped[VersionKind] = mapped_column(_enum(VersionKind, "kind"))
    version_no: Mapped[int] = mapped_column(Integer)
    status: Mapped[DocumentStatus] = mapped_column(
        _enum(DocumentStatus, "status"), default=DocumentStatus.DRAFT
    )
    declared_status: Mapped[DeclaredStatus] = mapped_column(
        _enum(DeclaredStatus, "declared_status")
    )
    amends_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_versions.id"))
    supersedes_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_versions.id"))
    filename: Mapped[str] = mapped_column(String(160))
    sha256: Mapped[str] = mapped_column(String(64))
    byte_size: Mapped[int] = mapped_column(Integer)
    page_count: Mapped[int] = mapped_column(Integer)
    storage_key: Mapped[str] = mapped_column(String(120), unique=True)
    uploaded_by: Mapped[str] = mapped_column(String(80))
    uploaded_at: Mapped[datetime] = _now()
    status_by: Mapped[str | None] = mapped_column(String(80))
    status_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status_reason: Mapped[str | None] = mapped_column(Text)
    #: The paragraph a reviewer relied on when accepting this version.
    acceptance_span_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("evidence_spans.id", use_alter=True)
    )

    agreement: Mapped[Agreement] = relationship(viewonly=True)
    spans: Mapped[list[EvidenceSpan]] = relationship(
        order_by="(EvidenceSpan.page, EvidenceSpan.ordinal)",
        foreign_keys="EvidenceSpan.document_id",
        viewonly=True,
    )
    flags: Mapped[list[DocumentFlag]] = relationship(
        order_by="DocumentFlag.created_at, DocumentFlag.id", viewonly=True
    )


class EvidenceSpan(Base):
    """One extracted paragraph. Its box is a fraction of the page, so it fits any rendering."""

    __tablename__ = "evidence_spans"
    __table_args__ = (UniqueConstraint("document_id", "page", "ordinal"),)

    id: Mapped[uuid.UUID] = _pk()
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE")
    )
    page: Mapped[int] = mapped_column(Integer)
    ordinal: Mapped[int] = mapped_column(Integer)
    char_start: Mapped[int] = mapped_column(Integer)
    char_end: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    x0: Mapped[float] = mapped_column(Float)
    y0: Mapped[float] = mapped_column(Float)
    x1: Mapped[float] = mapped_column(Float)
    y1: Mapped[float] = mapped_column(Float)

    @property
    def ref(self) -> str:
        """Short stable reference used in prompts, traces and the interface."""
        return f"p{self.page}.{self.ordinal}"


class DocumentFlag(Base):
    """A clause that needs a decision before the document can feed a calculation."""

    __tablename__ = "document_flags"

    id: Mapped[uuid.UUID] = _pk()
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"), index=True
    )
    span_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("evidence_spans.id"))
    code: Mapped[str] = mapped_column(String(60))
    message: Mapped[str] = mapped_column(Text)
    origin: Mapped[Origin] = mapped_column(_enum(Origin, "origin"))
    state: Mapped[FlagState] = mapped_column(_enum(FlagState, "state"), default=FlagState.OPEN)
    resolved_by: Mapped[str | None] = mapped_column(String(80))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()


class ExtractionRun(Base):
    """One attempt to read terms from a document, including the attempts that failed."""

    __tablename__ = "extraction_runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["document_id", "case_id"],
            ["document_versions.id", "document_versions.case_id"],
            ondelete="CASCADE",
        ),
        Index("ix_extraction_runs_history", "case_id", "started_at"),
    )

    id: Mapped[uuid.UUID] = _pk()
    case_id: Mapped[uuid.UUID] = mapped_column()
    document_id: Mapped[uuid.UUID] = mapped_column()
    method: Mapped[Origin] = mapped_column(_enum(Origin, "method"))
    status: Mapped[RunStatus] = mapped_column(_enum(RunStatus, "status"))
    model_name: Mapped[str | None] = mapped_column(String(120))
    schema_version: Mapped[str] = mapped_column(String(40))
    started_at: Mapped[datetime] = _now()
    started_by: Mapped[str] = mapped_column(String(80))
    elapsed_ms: Mapped[int | None] = mapped_column(Integer)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    tool_trace: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    #: Proposed values that were dropped because their citation did not check out.
    notes: Mapped[list[str]] = mapped_column(JSONB, default=list)
    error_code: Mapped[str | None] = mapped_column(String(60))
    error_message: Mapped[str | None] = mapped_column(Text)


class TermSnapshot(Base):
    """A complete reading of one document. Reviewing creates a new row; old rows are kept."""

    __tablename__ = "term_snapshots"
    __table_args__ = (
        ForeignKeyConstraint(
            ["document_id", "case_id"],
            ["document_versions.id", "document_versions.case_id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("document_id", "sequence_no"),
        Index(
            "uq_term_snapshots_approved",
            "document_id",
            unique=True,
            postgresql_where=text("state = 'approved'"),
        ),
        CheckConstraint("daily_rate IS NULL OR daily_rate > 0", name="rate_positive"),
        CheckConstraint("allowed_hours IS NULL OR allowed_hours >= 0", name="allowed_not_negative"),
        CheckConstraint(
            "state = 'candidate' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)",
            name="approval_is_attributed",
        ),
    )

    id: Mapped[uuid.UUID] = _pk()
    case_id: Mapped[uuid.UUID] = mapped_column()
    document_id: Mapped[uuid.UUID] = mapped_column()
    sequence_no: Mapped[int] = mapped_column(Integer)
    origin: Mapped[Origin] = mapped_column(_enum(Origin, "origin"))
    state: Mapped[TermState] = mapped_column(_enum(TermState, "state"))
    extraction_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("extraction_runs.id"))
    applicability: Mapped[Applicability | None] = mapped_column(
        _enum(Applicability, "applicability")
    )
    cargo_ref: Mapped[str | None] = mapped_column(String(40))
    discharge_port: Mapped[str | None] = mapped_column(String(80))
    currency: Mapped[str | None] = mapped_column(String(3))
    daily_rate: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    allowed_hours: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    start_rule: Mapped[StartRule | None] = mapped_column(_enum(StartRule, "start_rule"))
    nor_delay_hours: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    late_nor_delay_hours: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    rationale: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[str | None] = mapped_column(String(80))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _now()

    evidence: Mapped[list[TermEvidence]] = relationship(
        cascade="all, delete-orphan", order_by="TermEvidence.field"
    )


class TermEvidence(Base):
    """The paragraph behind one value, and whether a person changed what was proposed."""

    __tablename__ = "term_evidence"

    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("term_snapshots.id", ondelete="CASCADE"), primary_key=True
    )
    field: Mapped[str] = mapped_column(String(40), primary_key=True)
    span_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("evidence_spans.id"), index=True)
    origin: Mapped[Origin] = mapped_column(_enum(Origin, "origin"))
    corrected: Mapped[bool] = mapped_column(Boolean, default=False)

    span: Mapped[EvidenceSpan] = relationship()


class EventSet(Base):
    """One version of the port events, with the attestations the model depends on."""

    __tablename__ = "event_sets"
    __table_args__ = (
        UniqueConstraint("case_id", "version_no"),
        Index(
            "uq_event_sets_confirmed",
            "case_id",
            unique=True,
            postgresql_where=text("state = 'confirmed'"),
        ),
    )

    id: Mapped[uuid.UUID] = _pk()
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    version_no: Mapped[int] = mapped_column(Integer)
    supersedes_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("event_sets.id"))
    state: Mapped[EventSetState] = mapped_column(_enum(EventSetState, "state"))
    source: Mapped[EventSource] = mapped_column(_enum(EventSource, "source"))
    source_name: Mapped[str | None] = mapped_column(String(160))
    source_sha256: Mapped[str | None] = mapped_column(String(64))
    cargo_ref: Mapped[str] = mapped_column(String(40))
    discharge_port: Mapped[str] = mapped_column(String(80))
    nor_validity: Mapped[NorValidity] = mapped_column(_enum(NorValidity, "nor_validity"))
    single_full_parcel: Mapped[bool] = mapped_column(Boolean, default=False)
    continuous_time: Mapped[bool] = mapped_column(Boolean, default=False)
    no_post_disconnection_delay: Mapped[bool] = mapped_column(Boolean, default=False)
    basis: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = _now()
    reviewed_by: Mapped[str | None] = mapped_column(String(80))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    events: Mapped[list[PortEvent]] = relationship(
        cascade="all, delete-orphan", order_by="PortEvent.occurred_at"
    )


class PortEvent(Base):
    __tablename__ = "port_events"
    __table_args__ = (UniqueConstraint("event_set_id", "event"),)

    id: Mapped[uuid.UUID] = _pk()
    event_set_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("event_sets.id", ondelete="CASCADE"))
    event: Mapped[EventType] = mapped_column(_enum(EventType, "event"))
    #: Exactly what the source said, kept beside the UTC value the engine uses.
    original_text: Mapped[str] = mapped_column(String(40))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    remark: Mapped[str | None] = mapped_column(Text)


class AssessmentRun(Base):
    """An immutable result. Later changes mark it stale; they never alter its figures."""

    __tablename__ = "assessment_runs"
    __table_args__ = (
        UniqueConstraint("case_id", "run_no"),
        UniqueConstraint("case_id", "idempotency_key"),
        Index(
            "uq_assessment_runs_current",
            "case_id",
            unique=True,
            postgresql_where=text("stale_at IS NULL"),
        ),
        CheckConstraint("uncovered_exposure >= 0", name="exposure_not_negative"),
    )

    id: Mapped[uuid.UUID] = _pk()
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    run_no: Mapped[int] = mapped_column(Integer)
    idempotency_key: Mapped[str] = mapped_column(String(80))
    rule_version: Mapped[str] = mapped_column(String(40))
    event_set_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("event_sets.id"))
    currency: Mapped[str] = mapped_column(String(3))
    outgoing_amount: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    #: NULL when the sale gives no recovery, which is different from a recovery of zero.
    incoming_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    signed_difference: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    uncovered_exposure: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    trace: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_by: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = _now()
    stale_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stale_reason: Mapped[str | None] = mapped_column(Text)

    inputs: Mapped[list[AssessmentInput]] = relationship(cascade="all, delete-orphan")


class AssessmentInput(Base):
    """An approved term snapshot that fed an assessment."""

    __tablename__ = "assessment_inputs"

    assessment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assessment_runs.id", ondelete="CASCADE"), primary_key=True
    )
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("term_snapshots.id"), primary_key=True
    )
    role: Mapped[Role] = mapped_column(_enum(Role, "role"))


class ReviewDecision(Base):
    __tablename__ = "review_decisions"
    __table_args__ = (Index("ix_review_decisions_history", "case_id", "created_at"),)

    id: Mapped[uuid.UUID] = _pk()
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    #: Empty when the reviewer acted because the case was blocked.
    assessment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assessment_runs.id"))
    disposition: Mapped[ReviewStatus] = mapped_column(_enum(ReviewStatus, "disposition"))
    rationale: Mapped[str] = mapped_column(Text)
    decided_by: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = _now()


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_events_history", "case_id", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    actor: Mapped[str] = mapped_column(String(80))
    action: Mapped[str] = mapped_column(String(60))
    summary: Mapped[str] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_versions.id"))
    assessment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assessment_runs.id"))
    created_at: Mapped[datetime] = _now()


class StoredFile(Base):
    """An uploaded PDF, when documents are kept in the database instead of on disk."""

    __tablename__ = "stored_files"

    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = _now()
