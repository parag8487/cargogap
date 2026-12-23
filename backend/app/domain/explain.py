"""Plain-language explanation of an assessment, assembled only from engine results."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal

from .events import EventInputs
from .laytime import Assessment, CaseScope, ClockBasis, Leg, NorTiming, assess
from .terms import Applicability, Role
from .versions import AgreementTerms


def explain(
    scope: CaseScope, agreements: Mapping[Role, AgreementTerms], events: EventInputs
) -> list[str]:
    """Explain why the two sides differ and when the difference would close."""
    result = assess(scope, agreements, events)
    if result.signed_difference is None or events.nor_tendered is None:
        return []
    nor = events.nor_tendered
    charter, sale = result.leg(Role.CHARTER), result.leg(Role.SALE)
    lines = [_describe_leg(charter, nor)]
    if sale.applicability is Applicability.APPLICABLE:
        lines += [_describe_leg(sale, nor), _describe_drivers(charter, sale, result)]
        lines += _closing_condition(scope, agreements, events, charter, sale)
    else:
        lines.append(_describe_no_recovery(charter))
    lines.append("The purchase agreement gives no discharge demurrage recovery, so it is excluded.")
    return lines


def main_reason(result: Assessment) -> str | None:
    """The one sentence of the explanation that says why the two sides differ."""
    if result.signed_difference is None:
        return None
    charter, sale = result.leg(Role.CHARTER), result.leg(Role.SALE)
    if sale.applicability is Applicability.APPLICABLE:
        return _describe_drivers(charter, sale, result)
    return _describe_no_recovery(charter)


def _describe_no_recovery(charter: Leg) -> str:
    return (
        "There is no discharge demurrage recovery under the sale, so the whole charter "
        f"amount of {money(charter.amount)} is uncovered."
    )


def _describe_leg(leg: Leg, nor: datetime) -> str:
    name = "Charter" if leg.role is Role.CHARTER else "Sale"
    if leg.clock_basis is ClockBasis.DISCHARGE_COMMENCED:
        reason = "when discharge commenced"
    else:
        reason = f"{hours(leg.delay_hours)} after NOR"
        if leg.nor_timing is NorTiming.LATE:
            reason += ", because NOR was late against the agreed window"
    return (
        f"{name} time starts {reason}: {moment(leg.start_at, nor)}. "
        f"{hours(leg.excess_hours)} beyond the {hours(leg.allowed_hours)} allowance "
        f"gives {money(leg.amount)}."
    )


def _describe_drivers(charter: Leg, sale: Leg, result: Assessment) -> str:
    drivers = []
    if charter.start_at != sale.start_at and charter.start_at and sale.start_at:
        shift = sale.start_at - charter.start_at
        direction = "later" if shift > timedelta(0) else "earlier"
        gap = hours(_as_hours(abs(shift)))
        drivers.append(f"the sale clock starts {gap} {direction} than the charter clock")
    if charter.allowed_hours != sale.allowed_hours:
        drivers.append(
            f"allowed time differs ({hours(charter.allowed_hours)} charter, "
            f"{hours(sale.allowed_hours)} sale)"
        )
    if charter.daily_rate != sale.daily_rate:
        drivers.append(
            f"rates differ ({money(charter.daily_rate)} charter, "
            f"{money(sale.daily_rate)} sale per day)"
        )
    if not drivers:
        return "Both sides use the same clock, allowance and rate, so the modeled amounts match."

    difference = result.signed_difference or Decimal(0)
    sentence = _sentence_case("; ".join(drivers))
    if difference > 0 and len(drivers) == 1:
        sentence += f". This alone accounts for the full {money(difference)}"
    elif difference > 0:
        sentence += f". Together these leave {money(difference)} uncovered"
    elif difference < 0:
        sentence += (
            f". Modeled sale recovery exceeds the charter amount by {money(-difference)}, "
            "so no exposure is shown"
        )
    return f"{sentence}."


def _closing_condition(
    scope: CaseScope,
    agreements: Mapping[Role, AgreementTerms],
    events: EventInputs,
    charter: Leg,
    sale: Leg,
) -> list[str]:
    """Re-run the engine with discharge starting as soon as the earlier NOR clock would."""
    nor, commenced = events.nor_tendered, events.discharge_commenced
    if nor is None or commenced is None or charter.start_at == sale.start_at:
        return []
    earliest = min(start for start in (charter.start_at, sale.start_at) if start is not None)
    if commenced <= earliest:
        return []
    alternative = assess(scope, agreements, replace(events, discharge_commenced=earliest))
    if alternative.uncovered_exposure is None:
        return []
    return [
        f"Had discharge commenced at {moment(earliest, nor)}, the modeled gap would be "
        f"{money(alternative.uncovered_exposure)}."
    ]


def moment(value: datetime | None, nor: datetime) -> str:
    """Format a timestamp with its offset from NOR, the way a laytime statement reads."""
    if value is None:
        return "an unknown time"
    return f"{value:%d %b %Y %H:%M} UTC (T+{hours(_as_hours(value - nor))})"


def money(value: Decimal | None) -> str:
    return "no amount" if value is None else f"USD {value:,.2f}"


def hours(value: Decimal | None) -> str:
    if value is None:
        return "no time"
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return f"{text} h"


def _as_hours(duration: timedelta) -> Decimal:
    return Decimal(int(duration.total_seconds())) / 3600


def _sentence_case(text: str) -> str:
    return text[:1].upper() + text[1:]
