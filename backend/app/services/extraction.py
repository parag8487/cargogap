"""Propose terms for a document. Proposals never become operative without a reviewer."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.terms import TERM_FIELDS
from app.errors import AppError, ConflictError, RateLimitedError, UnavailableError
from app.extraction.candidates import (
    SCHEMA_VERSION,
    CandidateTerms,
    Paragraph,
    verify_citations,
)
from app.extraction.patterns import read_terms
from app.persistence.models import (
    AuditEvent,
    Case,
    DocumentFlag,
    DocumentVersion,
    EvidenceSpan,
    ExtractionRun,
    FlagState,
    Origin,
    RunStatus,
    TermEvidence,
    TermSnapshot,
    TermState,
)
from app.schemas import AssessmentView, ExtractRequest, NarrativeView

from .actor import Actor
from .assessments import assessment_view
from .cases import get_case, get_document, lock_case, record
from .inputs import commit_change, current_run, document_label
from .terms import next_sequence

_EXPLANATION_REQUESTED = "explanation_requested"


@dataclass(frozen=True, slots=True)
class Reading:
    """What an extractor returned, with the telemetry it actually reported."""

    candidate: CandidateTerms
    tool_trace: list[dict[str, Any]] = field(default_factory=list)
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class ModelBudget:
    """Model calls that may start in an hour."""

    per_workspace: int
    in_total: int


class LiveReader(Protocol):
    """A configured model. Raises ``AppError`` subclasses when the provider fails."""

    model_name: str

    def read(self, actor: Actor, case_id: uuid.UUID, document: DocumentVersion) -> Reading: ...

    def narrate(
        self, actor: Actor, case_id: uuid.UUID, assessment: AssessmentView
    ) -> NarrativeView: ...


def extract(
    session: Session,
    actor: Actor,
    case_id: uuid.UUID,
    request: ExtractRequest,
    live: LiveReader | None,
    budget: ModelBudget,
) -> ExtractionRun:
    """Run one extractor and store its verified proposal, or store why it failed."""
    case = get_case(session, actor, case_id)
    document = get_document(session, case, request.document_id)
    method = Origin(request.method)
    if method is Origin.MODEL:
        live = require_live(live)
        _check_budget(session, actor, budget)

    run = ExtractionRun(
        case_id=case.id,
        document_id=document.id,
        method=method,
        status=RunStatus.RUNNING,
        model_name=live.model_name if live and method is Origin.MODEL else None,
        schema_version=SCHEMA_VERSION,
        started_by=actor.name,
    )
    session.add(run)
    # Everything the reading needs is loaded before the commit, so that no transaction or
    # connection stays open while a slow provider answers.
    paragraphs = document_paragraphs(document)
    label = document_label(document.agreement.role, document.kind, document.version_no)
    session.commit()

    started = time.perf_counter()
    try:
        reading = (
            live.read(actor, case_id, document)
            if live and method is Origin.MODEL
            else Reading(read_terms(paragraphs))
        )
        run.elapsed_ms = _elapsed_ms(started)
        run.input_tokens, run.output_tokens = reading.input_tokens, reading.output_tokens
        run.tool_trace = reading.tool_trace
        run.status = RunStatus.SUCCEEDED
        candidate, run.notes = verify_citations(reading.candidate, paragraphs)
        case = lock_case(session, actor, case_id)
        _store_candidate(session, case, document, run, candidate)
        source = f"model {run.model_name}" if method is Origin.MODEL else "pattern matching"
        summary = f"Proposed terms for {label} using {source}"
        record(session, case, actor, "terms_proposed", summary, document_id=document.id)
        commit_change(session, case, actor, summary)
    except Exception as error:
        session.rollback()
        run.status = RunStatus.FAILED
        run.elapsed_ms = _elapsed_ms(started)
        if isinstance(error, AppError):
            run.error_code, run.error_message = error.code, error.message
        else:
            run.error_code, run.error_message = "internal_error", "The run stopped unexpectedly."
        session.commit()
        raise
    return run


def explain_result(
    session: Session,
    actor: Actor,
    case_id: uuid.UUID,
    live: LiveReader | None,
    budget: ModelBudget,
) -> NarrativeView:
    """Ask the model to describe the current result. The result itself is not touched."""
    live = require_live(live)
    case = get_case(session, actor, case_id)
    run = current_run(session, case)
    if run is None:
        raise ConflictError("stale_assessment", "There is no current result to explain.")
    _check_budget(session, actor, budget)
    current = assessment_view(run)
    # Recorded and committed first, so that a call which fails still counts against the budget.
    summary = f"Asked {live.model_name} to describe result {run.run_no}"
    record(session, case, actor, _EXPLANATION_REQUESTED, summary, assessment_id=run.id)
    session.commit()
    narrative = live.narrate(actor, case_id, current)
    tokens = (narrative.input_tokens or 0) + (narrative.output_tokens or 0)
    calls = len(narrative.tool_trace)
    record(
        session,
        case,
        actor,
        "explanation_written",
        f"{narrative.model_name} described result {run.run_no}",
        reason=f"{narrative.elapsed_ms} ms, {tokens} tokens, {calls} tool calls",
        assessment_id=run.id,
    )
    session.commit()
    return narrative


def require_live(live: LiveReader | None) -> LiveReader:
    if live is None:
        raise UnavailableError(
            "model_not_configured",
            "This needs a model. Set CARGOGAP_LLM_PROVIDER, CARGOGAP_LLM_MODEL and "
            "CARGOGAP_LLM_API_KEY, or continue without it.",
        )
    return live


def document_paragraphs(document: DocumentVersion) -> list[Paragraph]:
    return [Paragraph(span.ref, span.text) for span in document.spans]


def _store_candidate(
    session: Session,
    case: Case,
    document: DocumentVersion,
    run: ExtractionRun,
    candidate: CandidateTerms,
) -> None:
    spans = {span.ref: span for span in document.spans}
    cited = {name: value for name, value in candidate.cited() if name in TERM_FIELDS}
    session.add(
        TermSnapshot(
            case_id=case.id,
            document_id=document.id,
            sequence_no=next_sequence(session, document),
            origin=run.method,
            state=TermState.CANDIDATE,
            extraction_run_id=run.id,
            **{name: value.value for name, value in cited.items()},
            evidence=[
                TermEvidence(field=name, span_id=spans[value.paragraph].id, origin=run.method)
                for name, value in cited.items()
            ],
        )
    )
    _store_issues(session, document, run, candidate, spans)


def _store_issues(
    session: Session,
    document: DocumentVersion,
    run: ExtractionRun,
    candidate: CandidateTerms,
    spans: dict[str, EvidenceSpan],
) -> None:
    """Turn concerns raised by the extractor into flags, without repeating existing ones."""
    known = {(flag.span_id, flag.code, flag.message) for flag in document.flags}
    # While a paragraph is flagged, its reviewer has to judge all of it. Once that flag is
    # cleared, a different concern about the same paragraph counts again.
    open_spans = {flag.span_id for flag in document.flags if flag.state is FlagState.OPEN}
    proposals: list[tuple[uuid.UUID | None, str, str]] = []
    for issue in candidate.issues:
        span = spans.get(issue.paragraph) if issue.paragraph else None
        if span is None or span.id not in open_spans:
            proposals.append((span.id if span else None, issue.kind.value, issue.description))
    role = document.agreement.role
    if candidate.role is not None and candidate.role.value is not role:
        message = f"Filed as the {role.value} agreement, but it reads like the "
        message += f"{candidate.role.value.value} agreement."
        proposals.append((spans[candidate.role.paragraph].id, "role_mismatch", message))
    for span_id, code, message in proposals:
        if (span_id, code, message) not in known:
            session.add(
                DocumentFlag(
                    document_id=document.id,
                    span_id=span_id,
                    code=code,
                    message=message,
                    origin=run.method,
                )
            )


def _check_budget(session: Session, actor: Actor, budget: ModelBudget) -> None:
    since = datetime.now(UTC) - timedelta(hours=1)
    readings = (
        select(func.count())
        .select_from(ExtractionRun)
        .join(Case, Case.id == ExtractionRun.case_id)
        .where(ExtractionRun.method == Origin.MODEL, ExtractionRun.started_at > since)
    )
    explanations = (
        select(func.count())
        .select_from(AuditEvent)
        .join(Case, Case.id == AuditEvent.case_id)
        .where(AuditEvent.action == _EXPLANATION_REQUESTED, AuditEvent.created_at > since)
    )
    own = Case.workspace == actor.workspace
    if sum(session.scalar(q.where(own)) or 0 for q in (readings, explanations)) >= (
        budget.per_workspace
    ):
        raise RateLimitedError(
            "extraction_limit",
            f"The limit of {budget.per_workspace} model calls per hour has been reached.",
        )
    if sum(session.scalar(q) or 0 for q in (readings, explanations)) >= budget.in_total:
        raise RateLimitedError(
            "extraction_limit", "The model has been used a lot in the past hour. Try again later."
        )


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
