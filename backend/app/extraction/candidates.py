"""The typed shape of proposed terms, and the check that citations are real."""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.domain.terms import FIELD_LABELS, Applicability, Role, StartRule
from app.text import multi_line, single_line

SCHEMA_VERSION = "terms-1"

Hours = Annotated[Decimal, Field(ge=0, le=2000, decimal_places=2)]
Rate = Annotated[Decimal, Field(gt=0, le=10_000_000, decimal_places=2)]
ShortText = Annotated[str, Field(min_length=1, max_length=80), AfterValidator(single_line)]
ReferenceText = Annotated[str, Field(min_length=1, max_length=40), AfterValidator(single_line)]


@dataclass(frozen=True, slots=True)
class Paragraph:
    """A paragraph as an extractor sees it: a short reference and its text."""

    ref: str
    text: str


class Cited[T](BaseModel):
    """A proposed value with the words it was read from."""

    model_config = ConfigDict(frozen=True)

    value: T
    paragraph: str = Field(description="Reference of the paragraph, for example p1.7")
    quote: str = Field(
        min_length=3, max_length=600, description="Exact words copied from that paragraph"
    )


class IssueKind(StrEnum):
    UNSUPPORTED_CLAUSE = "unsupported_clause"
    MISSING_REFERENCE = "missing_reference"
    AMBIGUITY = "ambiguity"


class Issue(BaseModel):
    """Something the reviewer must settle before these terms can be used."""

    model_config = ConfigDict(frozen=True)

    kind: IssueKind
    description: Annotated[str, AfterValidator(multi_line)] = Field(min_length=3, max_length=400)
    paragraph: str | None = None


class CandidateTerms(BaseModel):
    """Terms proposed by an extractor. Leave a field empty when the document does not state it."""

    model_config = ConfigDict(frozen=True)

    role: Cited[Role] | None = Field(
        default=None,
        description="purchase: we buy the cargo. charter: vessel hire. sale: we sell the cargo.",
    )
    applicability: Cited[Applicability] | None = Field(
        default=None,
        description="Whether demurrage applies at the discharge port under this document.",
    )
    cargo_ref: Cited[ReferenceText] | None = None
    discharge_port: Cited[ShortText] | None = Field(default=None, description="Port name only.")
    currency: Cited[Annotated[str, Field(pattern=r"^[A-Z]{3}$")]] | None = Field(
        default=None, description="ISO 4217 code of the demurrage rate."
    )
    daily_rate: Cited[Rate] | None = Field(
        default=None, description="Demurrage rate per 24 hours, as a plain number."
    )
    allowed_hours: Cited[Hours] | None = Field(
        default=None, description="Free time allowed for discharge, in hours."
    )
    start_rule: Cited[StartRule] | None = Field(
        default=None,
        description=(
            "nor_delay_or_discharge: earlier of NOR plus one fixed delay, or discharge starting. "
            "idd_conditional: the delay depends on the indicative discharge window."
        ),
    )
    nor_delay_hours: Cited[Hours] | None = Field(
        default=None, description="Hours after NOR, or after an in-window NOR if conditional."
    )
    late_nor_delay_hours: Cited[Hours] | None = Field(
        default=None, description="Hours after a NOR tendered after the window closed."
    )
    issues: list[Issue] = Field(default_factory=list, max_length=20)

    def cited(self) -> Iterator[tuple[str, Cited[Any]]]:
        """Yield the fields that carry a value, including the document's role."""
        for name in type(self).model_fields:
            value = getattr(self, name)
            if isinstance(value, Cited):
                yield name, value


def verify_citations(
    candidate: CandidateTerms, paragraphs: Sequence[Paragraph]
) -> tuple[CandidateTerms, list[str]]:
    """Drop every value whose quote is not in the paragraph it cites.

    A surviving citation shows that the words exist. It does not show that the reading is right,
    which stays with the reviewer.
    """
    by_ref = {paragraph.ref: _normalise(paragraph.text) for paragraph in paragraphs}
    rejected: dict[str, None] = {}
    notes = []
    for name, cited in candidate.cited():
        text = by_ref.get(cited.paragraph)
        if text is None:
            reason = f"it cites {cited.paragraph}, which does not exist"
        elif _normalise(cited.quote) not in text:
            reason = f"its quote does not appear in {cited.paragraph}"
        else:
            continue
        rejected[name] = None
        notes.append(f"Dropped the proposed {FIELD_LABELS.get(name, name)}: {reason}.")
    issues = [
        issue if issue.paragraph in by_ref else issue.model_copy(update={"paragraph": None})
        for issue in candidate.issues
    ]
    return candidate.model_copy(update={**rejected, "issues": issues}), notes


_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_UNITS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}


def value_appears_in(value: object, text: str) -> bool:
    """Whether a value can be seen in the cited words. Rules and flags are judged by a person."""
    if isinstance(value, StrEnum):
        return True
    if isinstance(value, Decimal):
        return value in _numbers(text)
    return _normalise(str(value)) in _normalise(text)


def _numbers(text: str) -> set[Decimal]:
    found = set()
    for match in _NUMBER.findall(text):
        try:
            found.add(Decimal(match.replace(",", "")))
        except InvalidOperation:
            continue
    words = re.findall(r"[a-z]+", text.lower())
    for index, word in enumerate(words):
        following = words[index + 1] if index + 1 < len(words) else ""
        if word in _TENS:
            units = _UNITS.index(following) if following in _UNITS[1:10] else 0
            found.add(Decimal(_TENS[word] + units))
        elif word in _UNITS:
            found.add(Decimal(_UNITS.index(word)))
    return found


def _normalise(text: str) -> str:
    return " ".join(text.split()).casefold()
