"""Write a stored result as a small laytime statement."""

from __future__ import annotations

import csv
import io
from decimal import Decimal

from app.domain.terms import Applicability, Role
from app.persistence.models import AssessmentRun, Case
from app.schemas import LegView

from .assessments import assessment_view

_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def statement_csv(case: Case, run: AssessmentRun) -> str:
    """One row per step, with the charter and the sale side by side."""
    view = assessment_view(run)
    legs = {leg.role: leg for leg in view.trace.legs}
    sides = (legs[Role.CHARTER], legs[Role.SALE])
    status = f"Out of date: {view.stale_reason}" if view.stale_at else "Current"
    recovery = view.incoming_amount if view.incoming_amount is not None else "None"

    def line(name: str, value: str) -> tuple[str, str]:
        return name, safe_cell(value)

    rows: list[tuple[object, ...]] = [
        line("Case", case.label),
        line("Cargo", case.cargo_ref),
        line("Vessel", case.vessel),
        line("Discharge port", case.discharge_port),
        line("Result", f"{view.run_no}, calculated {view.created_at:%Y-%m-%d %H:%M} UTC"),
        line("Status", status),
        line("Rule version", view.rule_version),
        (),
        ("Item", "Charterparty", "Sales agreement"),
        ("Clock starts UTC", *(_time(leg, "start_at") for leg in sides)),
        ("Allowed time ends UTC", *(_time(leg, "free_until") for leg in sides)),
        ("Hoses disconnected UTC", *(_time(leg, "end_at") for leg in sides)),
        ("Hours counted", *(_number(leg.elapsed_hours) for leg in sides)),
        ("Allowed hours", *(_number(leg.allowed_hours) for leg in sides)),
        ("Chargeable hours", *(_number(leg.excess_hours) for leg in sides)),
        ("Rate USD per 24 h", *(_number(leg.daily_rate) for leg in sides)),
        ("Amount USD", *(leg.amount if leg.amount is not None else "None" for leg in sides)),
        ("Purchase agreement", _purchase(legs[Role.PURCHASE])),
        (),
        ("Charter demurrage USD", view.outgoing_amount),
        ("Sale recovery USD", recovery),
        ("Signed difference USD", view.signed_difference),
        ("Potential uncovered exposure USD", view.uncovered_exposure),
        (),
        *(("Limitation", text) for text in view.trace.limitations),
    ]
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\r\n").writerows(rows)
    # The byte-order mark tells Excel that the file is UTF-8, so accented names stay intact.
    return "\ufeff" + buffer.getvalue()


def safe_cell(text: str) -> str:
    """Stop a spreadsheet from running reviewer-entered text as a formula."""
    return f"'{text}" if text.startswith(_FORMULA_STARTS) else text


def _purchase(leg: LegView) -> str:
    if leg.applicability is Applicability.NOT_APPLICABLE:
        return "Excluded: no discharge demurrage recovery"
    return "Applies"


def _time(leg: LegView, name: str) -> str:
    value = getattr(leg, name)
    return f"{value:%Y-%m-%d %H:%M}" if value else ""


def _number(value: Decimal | None) -> str:
    if value is None:
        return ""
    text = f"{value:.2f}"
    return text.rstrip("0").rstrip(".") if "." in text else text
