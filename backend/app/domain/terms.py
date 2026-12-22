"""Typed commercial terms for the one demurrage family CargoGap supports."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, fields
from decimal import Decimal
from enum import StrEnum

SUPPORTED_CURRENCY = "USD"


class Role(StrEnum):
    PURCHASE = "purchase"
    CHARTER = "charter"
    SALE = "sale"


class Applicability(StrEnum):
    """Whether discharge-port demurrage applies under an agreement."""

    APPLICABLE = "applicable"
    NOT_APPLICABLE = "not_applicable"
    UNRESOLVED = "unresolved"


class StartRule(StrEnum):
    """How an agreement decides when discharge time begins to count."""

    #: Earlier of NOR + a fixed delay, or actual discharge commencement.
    NOR_DELAY_OR_DISCHARGE = "nor_delay_or_discharge"
    #: As above, but the delay depends on whether NOR met the indicative discharge window.
    IDD_CONDITIONAL = "idd_conditional"


@dataclass(frozen=True, slots=True)
class TermValues:
    """Values one document states. ``None`` means "not stated", never a default."""

    applicability: Applicability | None = None
    cargo_ref: str | None = None
    discharge_port: str | None = None
    currency: str | None = None
    daily_rate: Decimal | None = None
    allowed_hours: Decimal | None = None
    start_rule: StartRule | None = None
    nor_delay_hours: Decimal | None = None
    late_nor_delay_hours: Decimal | None = None

    def stated(self) -> Iterator[tuple[str, object]]:
        """Yield the fields this document actually states, in declaration order."""
        for name in TERM_FIELDS:
            value = getattr(self, name)
            if value is not None:
                yield name, value


TERM_FIELDS: tuple[str, ...] = tuple(field.name for field in fields(TermValues))

FIELD_LABELS: dict[str, str] = {
    "applicability": "discharge demurrage applicability",
    "cargo_ref": "cargo reference",
    "discharge_port": "discharge port",
    "currency": "currency",
    "daily_rate": "demurrage rate",
    "allowed_hours": "allowed laytime",
    "start_rule": "start rule",
    "nor_delay_hours": "delay after NOR",
    "late_nor_delay_hours": "delay after a late NOR",
}


def same_text(left: str, right: str) -> bool:
    """Compare references ignoring case and spacing, and nothing else."""
    return " ".join(left.split()).casefold() == " ".join(right.split()).casefold()
