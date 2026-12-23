"""Rule-based reader for the plain clause wording CargoGap knows.

No model is involved. It gives reviewers a starting point when no provider is configured, and it
is the baseline that live extraction is measured against. Wording it does not know yields nothing.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from decimal import Decimal
from typing import Any

from pydantic import ValidationError

from app.domain.terms import Applicability, Role, StartRule

from .candidates import CandidateTerms, Cited, Paragraph


def _pattern(expression: str) -> re.Pattern[str]:
    return re.compile(expression, re.IGNORECASE)


_ROLES = (
    (Role.CHARTER, _pattern(r"\bcharter\s?party\b")),
    (Role.PURCHASE, _pattern(r"\bpurchase (?:agreement|contract)\b")),
    (Role.SALE, _pattern(r"\bsales? (?:agreement|contract)\b")),
)
_CARGO = _pattern(r"\bcargo ref(?:erence)?\.?:?\s*([A-Z]{1,6}-\d{1,8})")
#: Case matters after the label: a port is a name, not whatever words come next.
_PORT = re.compile(r"\b(?i:discharge port):?\s*([A-Z][\w'-]*(?:\s[A-Z][\w'-]*){0,4})")
_ALLOWED = _pattern(
    # "0600 hours" is a time of day, not an allowance.
    r"\b(?:lay)?time allowed\b[^.]{0,40}?\b(?!0\d)(\d+(?:\.\d+)?)\s*(?:running |consecutive )?hours"
)
_RATE = _pattern(r"\bdemurrage\b[^.]{0,60}?\b([A-Z]{3})\s*(\d[\d,]*(?:\.\d{1,2})?)\s*per day\b")
_NO_DISCHARGE = _pattern(
    r"\bno liability\b.{0,80}\bdemurrage\b.{0,60}\bdischarge port"
    r"|\bdemurrage\b.{0,60}\bloading port only\b"
)
_LOADING_ONLY = _pattern(r"^(?=.*\bloading port\b)(?!.*\bdischarg)")
_CLOCK = _pattern(
    r"earlier of (\d+(?:\.\d+)?) hours after (?:a )?valid notice of readiness"
    r".{0,40}? and (?:the )?actual commencement of discharge"
)
_WINDOW = r"indicative discharge (?:date )?window"
_EITHER = _pattern(rf"\bwhether or not\b.{{0,80}}\b{_WINDOW}")
_LATE = _pattern(r"\btendered after the (?:indicative discharge (?:date )?)?window closes\b")
_IN_WINDOW = _pattern(rf"\btendered within the {_WINDOW}")


def read_terms(paragraphs: Sequence[Paragraph]) -> CandidateTerms:
    """Propose terms for a document, citing the paragraph behind each one."""
    fields: dict[str, Any] = {}
    fields["role"] = _role(paragraphs)
    fields["cargo_ref"] = _first(paragraphs, _CARGO, str)
    fields["discharge_port"] = _first(paragraphs, _PORT, str)
    fields["allowed_hours"] = _first(paragraphs, _ALLOWED, Decimal)
    for paragraph, match in _matches(paragraphs, _RATE):
        fields["currency"] = _cite(match.group(1).upper(), paragraph, match)
        fields["daily_rate"] = _cite(Decimal(match.group(2).replace(",", "")), paragraph, match)
        if not _LOADING_ONLY.search(paragraph.text):
            fields["applicability"] = _cite(Applicability.APPLICABLE, paragraph, match)
        break
    for paragraph, match in _matches(paragraphs, _NO_DISCHARGE):
        # The liability sentence is better evidence than the loading-port one, so keep the last.
        fields["applicability"] = _cite(Applicability.NOT_APPLICABLE, paragraph, match)
    fields.update(_clock(paragraphs))
    return CandidateTerms(
        **{name: value for name, value in fields.items() if value and _usable(name, value)}
    )


def _usable(name: str, value: Cited[Any]) -> bool:
    """Text such as "from 2400 hours" can match a pattern without holding a possible value."""
    try:
        CandidateTerms.model_validate({name: value})
    except ValidationError:
        return False
    return True


def _role(paragraphs: Sequence[Paragraph]) -> Cited[Role] | None:
    """The first agreement type named is the document's title."""
    for paragraph in paragraphs:
        for role, pattern in _ROLES:
            if match := pattern.search(paragraph.text):
                return _cite(role, paragraph, match)
    return None


def _clock(paragraphs: Sequence[Paragraph]) -> dict[str, Cited[Any]]:
    fields: dict[str, Cited[Any]] = {}
    for paragraph, match in _matches(paragraphs, _CLOCK):
        delay = _cite(Decimal(match.group(1)), paragraph, match)
        conditional = _cite(StartRule.IDD_CONDITIONAL, paragraph, match)
        if _EITHER.search(paragraph.text):
            fields |= {
                "start_rule": conditional,
                "nor_delay_hours": delay,
                "late_nor_delay_hours": delay,
            }
        elif _LATE.search(paragraph.text):
            fields |= {"start_rule": conditional, "late_nor_delay_hours": delay}
        elif _IN_WINDOW.search(paragraph.text):
            fields |= {"start_rule": conditional, "nor_delay_hours": delay}
        else:
            fields.setdefault(
                "start_rule", _cite(StartRule.NOR_DELAY_OR_DISCHARGE, paragraph, match)
            )
            fields.setdefault("nor_delay_hours", delay)
    return fields


def _matches(
    paragraphs: Iterable[Paragraph], pattern: re.Pattern[str]
) -> Iterable[tuple[Paragraph, re.Match[str]]]:
    for paragraph in paragraphs:
        if match := pattern.search(paragraph.text):
            yield paragraph, match


def _first[T](
    paragraphs: Sequence[Paragraph], pattern: re.Pattern[str], convert: Callable[[str], T]
) -> Cited[T] | None:
    for paragraph, match in _matches(paragraphs, pattern):
        return _cite(convert(match.group(1)), paragraph, match)
    return None


def _cite[T](value: T, paragraph: Paragraph, match: re.Match[str]) -> Cited[T]:
    return Cited(value=value, paragraph=paragraph.ref, quote=match.group(0))
