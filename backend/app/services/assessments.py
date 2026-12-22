"""Calculate, simulate and decide. Every figure comes from the domain engine."""

from __future__ import annotations

import uuid
from dataclasses import replace
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.events import EventType
from app.domain.explain import explain
from app.domain.laytime import RULE_VERSION, Assessment, AssessmentStatus
from app.domain.terms import Role
from app.errors import ConflictError, NotFoundError
from app.persistence.models import (
    AssessmentInput,
    AssessmentRun,
    Case,
    EventSet,
    ReviewDecision,
    ReviewStatus,
)
from app.schemas import (
    AssessmentView,
    BlockerView,
    CalculationView,
    DecisionCreate,
    LegView,
    ScenarioView,
    SimulateRequest,
    Trace,
)

from .actor import Actor
from .cases import check_revision, get_case, lock_case, record
from .events import parse_event_times
from .inputs import (
    CaseInputs,
    commit_change,
    current_run,
    event_inputs,
    load_inputs,
    run_matches,
)

_DECISION_SUMMARIES = {
    ReviewStatus.RISK_ACCEPTED: "Accepted the modeled exposure",
    ReviewStatus.CLARIFICATION_REQUESTED: "Marked for clarification",
    ReviewStatus.REFERRED_CONTRACTS: "Referred to contracts",
    ReviewStatus.REFERRED_CLAIMS: "Referred to claims",
}


def calculate(
    session: Session,
    actor: Actor,
    case_id: uuid.UUID,
    expected_revision: int,
    idempotency_key: str | None = None,
) -> CalculationView:
    """Store a result for the reviewed inputs, or report exactly what prevents one.

    Repeating a request never creates a second run: a known key or unchanged inputs return the
    existing result.
    """
    case = lock_case(session, actor, case_id)
    if idempotency_key and (previous := _run_by_key(session, case.id, idempotency_key)):
        return _calculated(previous)
    inputs = load_inputs(session, case)
    existing = current_run(session, case)
    if existing is not None and run_matches(session, existing, inputs):
        return _calculated(existing)
    check_revision(case, expected_revision)

    result = inputs.assess()
    if result.status is AssessmentStatus.BLOCKED or inputs.event_set_id is None:
        reasons = "; ".join(blocker.message for blocker in result.blockers)
        record(
            session, case, actor, "calculation_blocked", "Calculation was blocked", reason=reasons
        )
        session.commit()
        return CalculationView(
            status=AssessmentStatus.BLOCKED, assessment=None, blockers=blocker_views(result)
        )

    run_no = (
        session.scalars(
            select(func.coalesce(func.max(AssessmentRun.run_no), 0)).where(
                AssessmentRun.case_id == case.id
            )
        ).one()
        + 1
    )
    run = AssessmentRun(
        case_id=case.id,
        run_no=run_no,
        idempotency_key=idempotency_key or f"run-{run_no}-{uuid.uuid4()}",
        rule_version=RULE_VERSION,
        event_set_id=inputs.event_set_id,
        currency=result.currency,
        outgoing_amount=result.leg(Role.CHARTER).amount,
        incoming_amount=result.leg(Role.SALE).amount,
        signed_difference=result.signed_difference,
        uncovered_exposure=result.uncovered_exposure,
        trace=build_trace(inputs, result).model_dump(mode="json"),
        created_by=actor.name,
        inputs=[
            AssessmentInput(snapshot_id=uuid.UUID(snapshot), role=role)
            for role, agreement in inputs.agreements.items()
            for snapshot in agreement.snapshot_ids
        ],
    )
    session.add(run)
    try:
        session.flush()
    except IntegrityError as error:
        raise ConflictError(
            "duplicate_request", "This calculation was already submitted."
        ) from error
    summary = f"Result {run_no}: potential uncovered exposure USD {result.uncovered_exposure:,.2f}"
    record(session, case, actor, "calculated", summary, assessment_id=run.id)
    commit_change(session, case, actor, summary)
    return _calculated(run)


def simulate(
    session: Session, actor: Actor, case_id: uuid.UUID, request: SimulateRequest
) -> ScenarioView:
    """Run the engine on changed events. Nothing is written."""
    times = parse_event_times(request.events)
    inputs = load_inputs(session, get_case(session, actor, case_id))
    baseline = inputs.assess()
    scenario = inputs
    if inputs.events is not None:
        scenario = replace(inputs, events=inputs.events.with_times(times))
    return _scenario_view(scenario, scenario.assess(), baseline.uncovered_exposure)


def _scenario_view(
    scenario: CaseInputs, result: Assessment, baseline_exposure: Decimal | None
) -> ScenarioView:
    calculated = result.status is AssessmentStatus.CALCULATED
    return ScenarioView(
        status=result.status,
        currency=result.currency,
        rule_version=result.rule_version,
        outgoing_amount=result.leg(Role.CHARTER).amount if calculated else None,
        incoming_amount=result.leg(Role.SALE).amount if calculated else None,
        signed_difference=result.signed_difference,
        uncovered_exposure=result.uncovered_exposure,
        baseline_exposure=baseline_exposure,
        blockers=blocker_views(result),
        trace=build_trace(scenario, result),
    )


def recalculate(
    session: Session, case: Case, assessment_id: uuid.UUID, event_set_id: uuid.UUID
) -> ScenarioView:
    """Re-perform a stored result from its approved snapshots on a confirmed event version."""
    run = session.get(AssessmentRun, assessment_id)
    if run is None or run.case_id != case.id:
        raise NotFoundError("assessment_not_found", "This case has no such stored result.")
    event_set = session.get(EventSet, event_set_id)
    if event_set is None or event_set.case_id != case.id or event_set.reviewed_at is None:
        raise NotFoundError(
            "events_not_found", "Only a confirmed event version of this case can be used."
        )
    inputs = load_inputs(session, case, run=run)
    scenario = replace(inputs, events=event_inputs(event_set), event_set_id=event_set.id)
    return _scenario_view(scenario, scenario.assess(), run.uncovered_exposure)


def decide(
    session: Session, actor: Actor, case_id: uuid.UUID, request: DecisionCreate
) -> ReviewDecision:
    """Record a local review decision. It contacts nobody and approves no payment."""
    case = lock_case(session, actor, case_id)
    check_revision(case, request.expected_revision)
    current = current_run(session, case)
    if request.assessment_id is not None and (
        current is None or current.id != request.assessment_id
    ):
        raise ConflictError(
            "stale_assessment",
            "That result is out of date. Recalculate before recording a decision on it.",
        )
    if request.disposition is ReviewStatus.RISK_ACCEPTED and request.assessment_id is None:
        raise ConflictError(
            "assessment_required", "There is no current result whose risk could be accepted."
        )
    decision = ReviewDecision(
        case_id=case.id,
        assessment_id=request.assessment_id,
        disposition=request.disposition,
        rationale=request.rationale,
        decided_by=actor.name,
    )
    session.add(decision)
    case.review_status = ReviewStatus(request.disposition)
    record(
        session,
        case,
        actor,
        "decision_recorded",
        _DECISION_SUMMARIES[case.review_status],
        reason=request.rationale,
        assessment_id=request.assessment_id,
    )
    commit_change(session, case, actor, "A review decision was recorded")
    return decision


def build_trace(inputs: CaseInputs, result: Assessment) -> Trace:
    events = inputs.events
    return Trace(
        legs=[LegView.model_validate(leg) for leg in result.legs],
        events={event: events.get(event) if events else None for event in EventType},
        explanation=explain(inputs.scope, inputs.agreements, events) if events else [],
        limitations=list(result.limitations),
    )


def blocker_views(result: Assessment) -> list[BlockerView]:
    return [BlockerView.model_validate(blocker) for blocker in result.blockers]


def assessment_view(run: AssessmentRun) -> AssessmentView:
    return AssessmentView(
        **{
            name: getattr(run, name)
            for name in AssessmentView.model_fields
            if name not in ("snapshot_ids", "trace")
        },
        snapshot_ids=[item.snapshot_id for item in run.inputs],
        trace=Trace.model_validate(run.trace),
    )


def _calculated(run: AssessmentRun) -> CalculationView:
    return CalculationView(
        status=AssessmentStatus.CALCULATED, assessment=assessment_view(run), blockers=[]
    )


def _run_by_key(session: Session, case_id: uuid.UUID, key: str) -> AssessmentRun | None:
    return session.scalar(
        select(AssessmentRun).where(
            AssessmentRun.case_id == case_id, AssessmentRun.idempotency_key == key
        )
    )
