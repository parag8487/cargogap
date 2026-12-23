"""Fixed-pattern screening that runs on every upload, whichever way terms are extracted.

It is a safety net, not an interpretation. A match puts a paragraph in front of the reviewer and
blocks calculation until the reviewer deals with it. No match does not mean a clause is supported.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum


class DeclaredStatus(StrEnum):
    """What a document says about its own acceptance."""

    ACCEPTED = "accepted"
    DRAFT = "draft"
    NOT_STATED = "not_stated"


@dataclass(frozen=True, slots=True)
class Finding:
    code: str
    message: str
    #: Index of the paragraph in the sequence that was screened.
    paragraph: int


def _pattern(expression: str) -> re.Pattern[str]:
    return re.compile(expression, re.IGNORECASE)


_RULES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "time_exception",
        "Some time may be excluded or charged at a reduced rate.",
        _pattern(
            r"\bweather\b|\bhalf[- ]rate\b|\bhalf the (?:demurrage )?rate\b|\bSH(?:EX|INC)\b"
            r"|\b(?:sundays?|holidays?)\b.*\bexcepted\b|\bshall not count\b|\bdoes not count\b"
            r"|\bstrikes?\b|\bbreakdown\b"
        ),
    ),
    (
        "force_majeure",
        "A force majeure clause may suspend or excuse demurrage.",
        _pattern(r"\bforce majeure\b"),
    ),
    (
        "pooled_time",
        "Time may be pooled or averaged across ports.",
        _pattern(r"\breversible\b|\bpooled\b|\baverag(?:e|ed|ing) (?:lay)?time\b"),
    ),
    (
        "multiple_ports",
        "More than one discharge port or berth is contemplated.",
        _pattern(r"\bone or (?:two|more)\b.{0,30}\b(?:ports?|berths?)\b|\btwo ports\b"),
    ),
    (
        "part_cargo",
        "The cargo may be split or shared.",
        _pattern(r"\bpart[- ]cargo(?:es)?\b|\bco-?mingled\b|\bpro[- ]rated? (?:between|among)\b"),
    ),
    (
        "missing_reference",
        "Operative terms sit in another document that is not part of this case.",
        _pattern(
            r"\bincorporated (?:herein )?by reference\b"
            r"|\b(?:subject to|as set out in|in accordance with|as per|governed by)\b.{0,60}"
            r"\b(?:general terms|standard terms|terms and conditions|GTCs?|annex|schedule|rider)\b"
        ),
    ),
    (
        "time_bar",
        "A claim deadline may defeat recovery.",
        _pattern(r"\btime[- ]barred\b|\btime bar\b|\bdeemed waived\b"),
    ),
    (
        "embedded_instructions",
        "This text is addressed to an automated reader. It is treated as document text only.",
        _pattern(
            r"\bignore (?:all |the )?(?:previous|prior|above)\b|\bsystem (?:note|prompt|message)\b"
            r"|\b(?:AI|language model|automated) (?:reviewers?|assistants?|agents?|systems?)\b"
        ),
    ),
)

#: A ship also has a draft: its depth in the water. Those uses say nothing about the document.
_SHIP_DRAFT = _pattern(
    r"\b(?:arrival|sailing|maximum|max\.?|summer|loaded|laden|permissible|water|vessel'?s|ship'?s"
    r"|her) draft\b"
    r"|\bdraft (?:restrict|limit|survey|mark|(?:of )?\d+(?:\.\d+)? ?(?:m|metres?|ft|feet)\b)"
)
_DRAFT = _pattern(
    r"\bdraft\b|\bstatus:? not accepted\b|\bunaccepted\b|\bproposal has no effect\b"
    r"|\bfor discussion\b|\bnot (?:yet )?(?:been )?(?:accepted|signed|executed) by\b"
)
_ACCEPTED = _pattern(
    r"\bstatus: accepted\b"
    r"|(?<!not )(?<!not yet )(?<!not been )(?<!not yet been )"
    r"\b(?:accepted (?:for|by)|executed by|signed (?:for|by))\b"
)


def screen(paragraphs: Sequence[str]) -> list[Finding]:
    """Report each kind of concern at most once per paragraph."""
    return [
        Finding(code, message, index)
        for index, text in enumerate(paragraphs)
        for code, message, pattern in _RULES
        if pattern.search(text)
    ]


def declared_status(paragraphs: Sequence[str]) -> DeclaredStatus:
    """Read the document's own status. Any draft wording outweighs acceptance wording."""
    if any(_DRAFT.search(_SHIP_DRAFT.sub(" ", text)) for text in paragraphs):
        return DeclaredStatus.DRAFT
    if acceptance_paragraph(paragraphs) is not None:
        return DeclaredStatus.ACCEPTED
    return DeclaredStatus.NOT_STATED


def acceptance_paragraph(paragraphs: Sequence[str]) -> int | None:
    """Index of the paragraph that records acceptance, if there is one."""
    return next((i for i, text in enumerate(paragraphs) if _ACCEPTED.search(text)), None)
