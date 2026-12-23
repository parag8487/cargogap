from datetime import UTC, datetime

import pytest

from app.domain.events import TimestampError, parse_timestamp


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2030-01-10T00:00Z", datetime(2030, 1, 10, tzinfo=UTC)),
        ("2030-01-10T00:00:00+00:00", datetime(2030, 1, 10, tzinfo=UTC)),
        ("2030-01-10 04:00+04:00", datetime(2030, 1, 10, tzinfo=UTC)),
        ("2030-01-09T18:30-05:30", datetime(2030, 1, 10, tzinfo=UTC)),
    ],
)
def test_offsets_are_normalised_to_utc(text: str, expected: datetime) -> None:
    assert parse_timestamp(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "2030-01-10T00:00",
        "10/01/2030 00:00Z",
        "2030-01-10",
        "2030-01-10T00:00 LT",
        "2030-01-10T00:00 IST",
        "2030-02-30T00:00Z",
        "2030-01-10T24:30Z",
        "",
    ],
)
def test_ambiguous_or_invalid_timestamps_are_rejected(text: str) -> None:
    with pytest.raises(TimestampError):
        parse_timestamp(text)


@pytest.mark.parametrize(
    "text",
    ["9999-12-31T23:59-12:00", "0001-01-01T00:00+14:00", "1999-12-31T23:59Z", "2303-01-10T00:00Z"],
)
def test_years_outside_the_supported_range_are_rejected(text: str) -> None:
    with pytest.raises(TimestampError, match="2000 to 2100"):
        parse_timestamp(text)
