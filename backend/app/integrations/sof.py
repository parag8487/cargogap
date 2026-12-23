"""Read a statement of facts exported as CSV or JSON."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
)

from app.domain.events import EventType, TimestampError, parse_timestamp
from app.errors import invalid_fields
from app.text import single_line

MAX_SOF_BYTES = 256 * 1024
_HEADINGS = "cargo_ref, discharge_port, event, timestamp and remark"
_Cell = Annotated[str, AfterValidator(single_line)]


class _Row(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    cargo_ref: _Cell = Field(min_length=1, max_length=40)
    discharge_port: _Cell = Field(min_length=1, max_length=80)
    event: EventType
    timestamp: _Cell = Field(min_length=1, max_length=40)
    remark: _Cell | None = Field(default=None, max_length=500)


_ROWS = TypeAdapter(list[_Row])


@dataclass(frozen=True, slots=True)
class SofEntry:
    event: EventType
    original_text: str
    occurred_at: datetime
    remark: str | None


@dataclass(frozen=True, slots=True)
class StatementOfFacts:
    cargo_ref: str
    discharge_port: str
    entries: tuple[SofEntry, ...]


def parse_sof(filename: str, data: bytes) -> StatementOfFacts:
    """Parse and check every row. Any doubtful row refuses the whole file."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise invalid_fields("The file is not UTF-8 text.", ("file", "Export as UTF-8.")) from None
    raw = _json_rows(text) if filename.lower().endswith(".json") else _csv_rows(text)
    try:
        rows = _ROWS.validate_python(raw)
    except ValidationError as error:
        problems = [
            (
                f"row {int(item['loc'][0]) + 1}",
                f"{item['loc'][-1]}: {item['msg'].removeprefix('Value error, ')}",
            )
            for item in error.errors()
            if item["loc"]
        ]
        raise invalid_fields(
            f"Some rows could not be read. Expected columns: {_HEADINGS}.", *problems[:10]
        ) from None
    if not rows:
        raise invalid_fields("The file has no events.", ("file", f"Expected columns: {_HEADINGS}."))
    return _check(rows)


def _check(rows: list[_Row]) -> StatementOfFacts:
    problems: list[tuple[str, str]] = []
    entries: dict[EventType, SofEntry] = {}
    for row in rows:
        if (row.cargo_ref, row.discharge_port) != (rows[0].cargo_ref, rows[0].discharge_port):
            problems.append((row.event.value, "This row is for a different cargo or port."))
        if row.event in entries:
            problems.append((row.event.value, "This event is listed more than once."))
            continue
        try:
            occurred_at = parse_timestamp(row.timestamp)
        except TimestampError as error:
            problems.append((row.event.value, str(error)))
            continue
        entries[row.event] = SofEntry(row.event, row.timestamp, occurred_at, row.remark or None)
    if problems:
        raise invalid_fields("The statement of facts has unclear entries.", *problems)
    return StatementOfFacts(rows[0].cargo_ref, rows[0].discharge_port, tuple(entries.values()))


def _csv_rows(text: str) -> list[dict[str, str]]:
    # newline=None also accepts the bare carriage returns of old spreadsheet exports.
    lines = io.StringIO(text, newline=None)
    try:
        return [{k: v or "" for k, v in row.items() if k} for row in csv.DictReader(lines)]
    except csv.Error:
        raise invalid_fields("The file is not valid CSV.", ("file", "Check the export.")) from None


def _json_rows(text: str) -> object:
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        raise invalid_fields("The file is not valid JSON.", ("file", "Check the export.")) from None
