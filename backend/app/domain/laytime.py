"""Deterministic laytime and demurrage engine.

Pure functions over reviewed inputs: no I/O, no framework and no model output. Durations are
integer seconds and money is ``Decimal``. Each leg is rounded half-up to the cent once, and the
difference is taken between the rounded legs so that the printed statement foots.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from .blockers import Blocker
from .events import EVENT_LABELS, EventInputs, EventType, NorValidity
from .terms import (
    FIELD_LABELS,
    SUPPORTED_CURRENCY,
    Applicability,
    Role,
    StartRule,
    TermValues,
    same_text,
)
from .versions import AgreementTerms

RULE_VERSION = "laytime-1.1.0"

LIMITATIONS: tuple[str, ...] = (
    "Conditional model of reviewed inputs. Not a loss, a claim, or a legal entitlement.",
    "One full cargo, one discharge port, USD, continuous counted time.",
    "Exclusions, half-rate time, pooling, weather, part cargo and document delays are not modeled.",
    "A zero gap holds only for the reviewed terms and events shown here.",
)

_CENT = Decimal("0.01")
_SECONDS_PER_HOUR = Decimal(3600)
_SECONDS_PER_DAY = Decimal(86400)


class AssessmentStatus(StrEnum):
    CALCULATED = "calculated"
    BLOCKED = "blocked"


class NorTiming(StrEnum):
    IN_WINDOW = "in_window"
    LATE = "late"


class ClockBasis(StrEnum):
    NOR_DELAY = "nor_delay"
    DISCHARGE_COMMENCED = "discharge_commenced"


class SegmentKind(StrEnum):
    WAITING = "waiting"
    FREE = "free"
    CHARGEABLE = "chargeable"


@dataclass(frozen=True, slots=True)
class CaseScope:
    """The cargo and port every agreement and event record must match."""

    cargo_ref: str
    discharge_port: str


@dataclass(frozen=True, slots=True)
class Segment:
    kind: SegmentKind
    start_at: datetime
    end_at: datetime

    @property
    def hours(self) -> Decimal:
        return _hours(self.end_at - self.start_at)


@dataclass(frozen=True, slots=True)
class Leg:
    """One agreement's line in the statement. Amounts are ``None`` when it does not apply."""

    role: Role
    applicability: Applicability
    evidence: Mapping[str, tuple[str, ...]]
    start_rule: StartRule | None = None
    nor_timing: NorTiming | None = None
    delay_hours: Decimal | None = None
    clock_basis: ClockBasis | None = None
    start_at: datetime | None = None
    free_until: datetime | None = None
    end_at: datetime | None = None
    elapsed_hours: Decimal | None = None
    allowed_hours: Decimal | None = None
    excess_hours: Decimal | None = None
    daily_rate: Decimal | None = None
    currency: str | None = None
    amount: Decimal | None = None
    segments: tuple[Segment, ...] = ()


@dataclass(frozen=True, slots=True)
class Assessment:
    status: AssessmentStatus
    legs: tuple[Leg, ...]
    signed_difference: Decimal | None
    uncovered_exposure: Decimal | None
    blockers: tuple[Blocker, ...]
    currency: str = SUPPORTED_CURRENCY
    rule_version: str = RULE_VERSION
    limitations: tuple[str, ...] = LIMITATIONS

    def leg(self, role: Role) -> Leg:
        return next(leg for leg in self.legs if leg.role is role)


def assess(
    scope: CaseScope, agreements: Mapping[Role, AgreementTerms], events: EventInputs | None
) -> Assessment:
    """Compare outgoing charter demurrage with applicable sale recovery.

    Returns a blocked assessment with no figures whenever any input is missing, contradictory
    or outside the supported rule family.
    """
    blockers = _agreement_blockers(scope, agreements)
    if events is None:
        blockers.append(
            Blocker(
                "events_missing",
                "There are no confirmed port events for this case.",
                "Import a statement of facts or enter the events, then confirm them.",
            )
        )
    else:
        blockers.extend(_event_blockers(scope, agreements, events))
    if blockers or events is None:
        return Assessment(AssessmentStatus.BLOCKED, (), None, None, tuple(blockers))

    legs = tuple(_leg(agreements[role], events) for role in Role)
    outgoing = next(leg.amount for leg in legs if leg.role is Role.CHARTER)
    incoming = next(leg.amount for leg in legs if leg.role is Role.SALE)
    # The charter leg always carries an amount here: _agreement_blockers requires it to apply.
    difference = (outgoing or Decimal(0)) - (incoming or Decimal(0))
    return Assessment(
        status=AssessmentStatus.CALCULATED,
        legs=legs,
        signed_difference=difference.quantize(_CENT),
        uncovered_exposure=max(Decimal(0), difference).quantize(_CENT),
        blockers=(),
    )


def _leg(agreement: AgreementTerms, events: EventInputs) -> Leg:
    terms = agreement.terms
    evidence = {name: source.evidence_ids for name, source in agreement.sources.items()}
    if terms.applicability is not Applicability.APPLICABLE:
        return Leg(agreement.role, Applicability.NOT_APPLICABLE, evidence)

    nor = _known(events.nor_tendered)
    commenced = _known(events.discharge_commenced)
    end = _known(events.hoses_disconnected)
    rate = _known(terms.daily_rate)
    allowed = _known(terms.allowed_hours)

    timing = _nor_timing(terms, events)
    delay = _known(
        terms.late_nor_delay_hours if timing is NorTiming.LATE else terms.nor_delay_hours
    )
    nor_clock = nor + _duration(delay)
    start = min(nor_clock, commenced)
    free_until = min(start + _duration(allowed), end)
    excess = max(timedelta(0), end - start - _duration(allowed))
    amount = _seconds(excess) * rate / _SECONDS_PER_DAY
    spans = (
        Segment(SegmentKind.WAITING, nor, start),
        Segment(SegmentKind.FREE, start, free_until),
        Segment(SegmentKind.CHARGEABLE, free_until, end),
    )
    return Leg(
        role=agreement.role,
        applicability=Applicability.APPLICABLE,
        evidence=evidence,
        start_rule=terms.start_rule,
        nor_timing=timing,
        delay_hours=delay,
        clock_basis=(
            ClockBasis.NOR_DELAY if nor_clock <= commenced else ClockBasis.DISCHARGE_COMMENCED
        ),
        start_at=start,
        free_until=free_until,
        end_at=end,
        elapsed_hours=_hours(end - start),
        allowed_hours=allowed,
        excess_hours=_hours(excess),
        daily_rate=rate,
        currency=terms.currency,
        amount=amount.quantize(_CENT, ROUND_HALF_UP),
        segments=tuple(span for span in spans if span.end_at > span.start_at),
    )


def _nor_timing(terms: TermValues, events: EventInputs) -> NorTiming | None:
    """Classify NOR against the IDD window. The window's closing minute still counts as in."""
    if terms.start_rule is not StartRule.IDD_CONDITIONAL:
        return None
    late = _known(events.nor_tendered).replace(second=0, microsecond=0) > _known(events.idd_end)
    return NorTiming.LATE if late else NorTiming.IN_WINDOW


def _agreement_blockers(
    scope: CaseScope, agreements: Mapping[Role, AgreementTerms]
) -> list[Blocker]:
    blockers: list[Blocker] = []
    for role in Role:
        agreement = agreements[role]
        blockers.extend(agreement.blockers)
        if agreement.snapshot_ids:
            blockers.extend(_scope_blockers(scope, role, agreement.terms))
            blockers.extend(_applicability_blockers(role, agreement.terms))
            if agreement.terms.applicability is Applicability.APPLICABLE:
                blockers.extend(_rule_blockers(role, agreement.terms))
    return blockers


def _scope_blockers(scope: CaseScope, role: Role, terms: TermValues) -> list[Blocker]:
    checks = (
        ("cargo_ref", "cargo_mismatch", terms.cargo_ref, scope.cargo_ref),
        ("discharge_port", "port_mismatch", terms.discharge_port, scope.discharge_port),
    )
    blockers = []
    for name, code, stated, expected in checks:
        if stated is None:
            blockers.append(_missing_term(role, name))
        elif not same_text(stated, expected):
            blockers.append(
                Blocker(
                    code,
                    f"The {role.value} agreement states {FIELD_LABELS[name]} {stated}; "
                    f"this case is for {expected}.",
                    "Check that the right document was uploaded to this case.",
                    role,
                    name,
                )
            )
    return blockers


def _applicability_blockers(role: Role, terms: TermValues) -> list[Blocker]:
    if terms.applicability in (None, Applicability.UNRESOLVED):
        return [
            Blocker(
                "applicability_unresolved",
                f"It is not settled whether discharge demurrage applies under the {role.value} "
                "agreement.",
                "Cite the clause that includes or excludes discharge-port demurrage.",
                role,
                "applicability",
            )
        ]
    if role is Role.PURCHASE and terms.applicability is Applicability.APPLICABLE:
        return [
            Blocker(
                "purchase_recovery_unsupported",
                "The purchase agreement also provides for discharge demurrage. Combining two "
                "recovery legs is outside the supported rules.",
                "Refer the purchase clause for contract review.",
                role,
                "applicability",
            )
        ]
    if role is Role.CHARTER and terms.applicability is Applicability.NOT_APPLICABLE:
        return [
            Blocker(
                "charter_must_apply",
                "Without charter demurrage at discharge there is no outgoing amount to compare.",
                "Confirm the charterparty's discharge demurrage clause.",
                role,
                "applicability",
            )
        ]
    return []


def _rule_blockers(role: Role, terms: TermValues) -> list[Blocker]:
    required = ["currency", "daily_rate", "allowed_hours", "start_rule", "nor_delay_hours"]
    if terms.start_rule is StartRule.IDD_CONDITIONAL:
        required.append("late_nor_delay_hours")
    blockers = [_missing_term(role, name) for name in required if getattr(terms, name) is None]

    if terms.currency is not None and terms.currency != SUPPORTED_CURRENCY:
        blockers.append(
            Blocker(
                "unsupported_currency",
                f"The {role.value} rate is in {terms.currency}. Only USD is supported.",
                "Refer the case for manual calculation.",
                role,
                "currency",
            )
        )
    limits = (
        ("daily_rate", terms.daily_rate, False),
        ("allowed_hours", terms.allowed_hours, True),
        ("nor_delay_hours", terms.nor_delay_hours, True),
        ("late_nor_delay_hours", terms.late_nor_delay_hours, True),
    )
    blockers.extend(
        Blocker(
            "invalid_term",
            f"The {role.value} {FIELD_LABELS[name]} of {value} is not usable.",
            "Correct the value against the cited clause.",
            role,
            name,
        )
        for name, value, zero_allowed in limits
        if value is not None and (value < 0 or (value == 0 and not zero_allowed))
    )
    return blockers


def _event_blockers(
    scope: CaseScope, agreements: Mapping[Role, AgreementTerms], events: EventInputs
) -> list[Blocker]:
    blockers = [
        *_event_scope_blockers(scope, events),
        *_attestation_blockers(events),
    ]
    needs_idd = any(
        agreement.terms.applicability is Applicability.APPLICABLE
        and agreement.terms.start_rule is StartRule.IDD_CONDITIONAL
        for agreement in agreements.values()
    )
    required = [EventType.NOR_TENDERED, EventType.DISCHARGE_COMMENCED, EventType.HOSES_DISCONNECTED]
    if needs_idd:
        required += [EventType.IDD_START, EventType.IDD_END]
    blockers.extend(
        Blocker(
            "missing_event",
            f"{EVENT_LABELS[event]}: no time is recorded.",
            "Supply the statement of facts entry or other evidence for this event.",
            field=event.value,
        )
        for event in required
        if events.get(event) is None
    )
    blockers.extend(_chronology_blockers(events, needs_idd=needs_idd))
    return blockers


def _event_scope_blockers(scope: CaseScope, events: EventInputs) -> list[Blocker]:
    checks = (
        ("cargo_ref", "cargo_mismatch", events.cargo_ref, scope.cargo_ref),
        ("discharge_port", "port_mismatch", events.discharge_port, scope.discharge_port),
    )
    return [
        Blocker(
            code,
            f"The port events are for {stated}; this case is for {expected}.",
            "Import the statement of facts that belongs to this cargo and port.",
            field=name,
        )
        for name, code, stated, expected in checks
        if not same_text(stated, expected)
    ]


def _attestation_blockers(events: EventInputs) -> list[Blocker]:
    blockers = []
    if events.nor_validity is not NorValidity.VALID:
        blockers.append(
            Blocker(
                "nor_validity_unconfirmed",
                "The notice of readiness has not been confirmed as valid."
                if events.nor_validity is NorValidity.UNREVIEWED
                else "The validity of the notice of readiness is disputed.",
                "Confirm NOR validity with its basis, or refer the dispute.",
                field="nor_validity",
            )
        )
    assumptions = (
        ("single_full_parcel", events.single_full_parcel, "one full cargo parcel"),
        ("continuous_time", events.continuous_time, "continuous time with no deductions"),
        (
            "no_post_disconnection_delay",
            events.no_post_disconnection_delay,
            "no delay after hose disconnection",
        ),
    )
    blockers.extend(
        Blocker(
            "assumption_unconfirmed",
            f"Nobody has confirmed {text}, which this calculation requires.",
            "Confirm it on the port events, or refer the case for manual calculation.",
            field=name,
        )
        for name, confirmed, text in assumptions
        if not confirmed
    )
    return blockers


def _chronology_blockers(events: EventInputs, *, needs_idd: bool) -> list[Blocker]:
    nor, commenced, end = (
        events.nor_tendered,
        events.discharge_commenced,
        events.hoses_disconnected,
    )
    blockers = []
    if nor and commenced and commenced < nor:
        blockers.append(
            Blocker(
                "commencement_before_nor",
                "Discharge is recorded as starting before NOR was tendered.",
                "Check both timestamps. Discharge before NOR is outside the supported rules.",
                field=EventType.DISCHARGE_COMMENCED.value,
            )
        )
    if commenced and end and end <= commenced:
        blockers.append(
            Blocker(
                "end_before_commencement",
                "Hoses are recorded as disconnected at or before the start of discharge.",
                "Correct the end time so that it falls after discharge commenced.",
                field=EventType.HOSES_DISCONNECTED.value,
            )
        )
    if needs_idd and events.idd_start and events.idd_end:
        if events.idd_end <= events.idd_start:
            blockers.append(
                Blocker(
                    "idd_window_invalid",
                    "The indicative discharge window closes before it opens.",
                    "Correct the agreed window against the sale agreement.",
                    field=EventType.IDD_END.value,
                )
            )
        elif nor and nor < events.idd_start:
            blockers.append(
                Blocker(
                    "early_nor_unsupported",
                    "NOR was tendered before the indicative discharge window opened. "
                    "Early arrival is outside the supported rules.",
                    "Refer the early-arrival terms for contract review.",
                    field=EventType.NOR_TENDERED.value,
                )
            )
    return blockers


def _missing_term(role: Role, name: str) -> Blocker:
    return Blocker(
        "missing_term",
        f"The {role.value} agreement has no reviewed {FIELD_LABELS[name]}.",
        "Find the clause that states it, or ask the counterparty for the missing terms.",
        role,
        name,
    )


def _known[T](value: T | None) -> T:
    """Narrow a value the blocker checks have already guaranteed."""
    if value is None:
        raise ValueError("engine reached a calculation with an unchecked input")
    return value


def _duration(hours: Decimal) -> timedelta:
    return timedelta(seconds=int((hours * _SECONDS_PER_HOUR).to_integral_value(ROUND_HALF_UP)))


def _seconds(duration: timedelta) -> Decimal:
    return Decimal(duration.days * 86400 + duration.seconds)


def _hours(duration: timedelta) -> Decimal:
    return _seconds(duration) / _SECONDS_PER_HOUR
