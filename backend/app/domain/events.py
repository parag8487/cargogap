"""Port events and the reviewer attestations the supported fixture depends on."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class TimestampError(ValueError):
    """A timestamp is malformed or does not say which timezone it is in."""


class NorValidity(StrEnum):
    VALID = "valid"
    DISPUTED = "disputed"
    UNREVIEWED = "unreviewed"


class EventType(StrEnum):
    NOR_TENDERED = "nor_tendered"
    IDD_START = "idd_start"
    IDD_END = "idd_end"
    DISCHARGE_COMMENCED = "discharge_commenced"
    HOSES_DISCONNECTED = "hoses_disconnected"


EVENT_LABELS: dict[EventType, str] = {
    EventType.NOR_TENDERED: "NOR tendered",
    EventType.IDD_START: "IDD window opens",
    EventType.IDD_END: "IDD window closes",
    EventType.DISCHARGE_COMMENCED: "Discharge commenced",
    EventType.HOSES_DISCONNECTED: "Hoses disconnected",
}


@dataclass(frozen=True, slots=True)
class EventInputs:
    """Normalised UTC events for one discharge. ``None`` means the event is not evidenced."""

    cargo_ref: str
    discharge_port: str
    nor_tendered: datetime | None
    idd_start: datetime | None
    idd_end: datetime | None
    discharge_commenced: datetime | None
    hoses_disconnected: datetime | None
    nor_validity: NorValidity
    single_full_parcel: bool
    continuous_time: bool
    no_post_disconnection_delay: bool

    def get(self, event: EventType) -> datetime | None:
        value: datetime | None = getattr(self, event.value)
        return value

    def with_times(self, times: Mapping[EventType, datetime | None]) -> EventInputs:
        """Copy with some event times changed or removed, for a scenario."""
        changes: dict[str, Any] = {event.value: time for event, time in times.items()}
        return replace(self, **changes)


#: A year outside this range is a typing error, not a port event.
_FIRST_YEAR, _LAST_YEAR = 2000, 2100
_ISO_WITH_OFFSET = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?(Z|[+-]\d{2}:\d{2})")


def parse_timestamp(text: str) -> datetime:
    """Parse ISO 8601 with an explicit offset and normalise it to UTC.

    Local-time suffixes and day/month orderings are rejected rather than guessed, because a
    wrong guess moves money.
    """
    candidate = text.strip()
    if not _ISO_WITH_OFFSET.fullmatch(candidate):
        raise TimestampError(
            f"'{candidate}' must be an ISO 8601 date and time with a UTC offset, "
            "for example 2030-01-10T00:00Z or 2030-01-10T04:00+04:00."
        )
    try:
        moment = datetime.fromisoformat(candidate)
    except ValueError as error:
        raise TimestampError(f"'{candidate}' is not a real date and time.") from error
    if not _FIRST_YEAR <= moment.year <= _LAST_YEAR:
        raise TimestampError(
            f"'{candidate}' is not in the years {_FIRST_YEAR} to {_LAST_YEAR}. Check the year."
        )
    return moment.astimezone(UTC)
