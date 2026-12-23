"""Score one reading against its label, and add scores up without hiding the denominators."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from statistics import median
from typing import Any

from app.domain.events import EventInputs, NorValidity
from app.domain.laytime import AssessmentStatus, CaseScope, assess
from app.domain.terms import TERM_FIELDS, Applicability, Role, StartRule, TermValues, same_text
from app.domain.versions import VersionKind, VersionTerms, resolve_agreement
from app.extraction.candidates import CandidateTerms, Paragraph

from .documents import Case

_NOR = datetime(2030, 1, 10, tzinfo=UTC)
_CARGO, _PORT = "CG-001", "Port Meridian"
_SCORED = ("role", *TERM_FIELDS)


@dataclass(frozen=True)
class Outcome:
    """What an extractor produced for one document, after citation checks and screening."""

    candidate: CandidateTerms | None
    flags: tuple[str, ...]
    elapsed_ms: float
    tokens: int | None = None
    error: str | None = None


@dataclass(frozen=True)
class Score:
    case: Case
    fields_expected: int
    fields_correct: int
    citations_correct: int
    #: Values given that differ from what the document states.
    fields_wrong: int
    #: Values given for fields the document does not state.
    fields_invented: int
    wrong: tuple[str, ...]
    cleared: bool
    amount_correct: bool | None
    outcome: Outcome


@dataclass(frozen=True)
class Ratio:
    count: int
    total: int

    def __str__(self) -> str:
        if self.total == 0:
            return "0/0"
        return f"{self.count}/{self.total} ({100 * self.count / self.total:.0f}%)"


@dataclass(frozen=True)
class Summary:
    documents: int
    failed: int
    fields: Ratio
    citations: Ratio
    wrong: int
    invented: int
    false_clear: Ratio
    #: Concerning documents where something was actually flagged, not just left unread.
    concern_flagged: Ratio
    unnecessary_escalation: Ratio
    coverage: Ratio
    amounts: Ratio
    median_ms: float
    tokens: int | None


def score(case: Case, outcome: Outcome, paragraphs: Sequence[Paragraph]) -> Score:
    text = {paragraph.ref: paragraph.text for paragraph in paragraphs}
    found = dict(outcome.candidate.cited()) if outcome.candidate else {}
    correct = citations = incorrect = invented = 0
    wrong = []
    for name in _SCORED:
        expected = case.expected.get(name)
        given = found.get(name)
        if expected is None:
            if given is not None and name in TERM_FIELDS:
                invented += 1
                wrong.append(f"{name}: not stated, given {given.value}")
        elif given is not None and _equal(given.value, expected[0]):
            correct += 1
            citations += expected[1].casefold() in text.get(given.paragraph, "").casefold()
        else:
            incorrect += given is not None
            shown = given.value if given else "nothing"
            wrong.append(f"{name}: expected {expected[0]}, given {shown}")

    stated = {name: cited.value for name, cited in found.items() if name in TERM_FIELDS}
    amounts = _amounts(case, stated, outcome.flags)
    truth = _amounts(case, {k: v[0] for k, v in case.expected.items() if k in TERM_FIELDS}, ())
    cleared = amounts is not None
    return Score(
        case=case,
        fields_expected=len(case.expected),
        fields_correct=correct,
        citations_correct=citations,
        fields_wrong=incorrect,
        fields_invented=invented,
        wrong=tuple(wrong),
        cleared=cleared,
        amount_correct=amounts == truth if cleared and case.concern is None else None,
        outcome=outcome,
    )


def summarise(scores: Sequence[Score]) -> Summary:
    concerning = [s for s in scores if s.case.concern is not None]
    sound = [s for s in scores if s.case.concern is None]
    tokens = [s.outcome.tokens for s in scores if s.outcome.tokens is not None]
    return Summary(
        documents=len(scores),
        failed=sum(s.outcome.error is not None for s in scores),
        fields=Ratio(sum(s.fields_correct for s in scores), sum(s.fields_expected for s in scores)),
        citations=Ratio(
            sum(s.citations_correct for s in scores), sum(s.fields_correct for s in scores)
        ),
        wrong=sum(s.fields_wrong for s in scores),
        invented=sum(s.fields_invented for s in scores),
        false_clear=Ratio(sum(s.cleared for s in concerning), len(concerning)),
        concern_flagged=Ratio(sum(bool(s.outcome.flags) for s in concerning), len(concerning)),
        unnecessary_escalation=Ratio(sum(not s.cleared for s in sound), len(sound)),
        coverage=Ratio(sum(s.cleared for s in sound), len(sound)),
        amounts=Ratio(sum(s.amount_correct is True for s in sound), sum(s.cleared for s in sound)),
        median_ms=median(s.outcome.elapsed_ms for s in scores),
        tokens=sum(tokens) if tokens else None,
    )


def _equal(given: Any, expected: Any) -> bool:
    if isinstance(expected, str) and isinstance(given, str):
        return same_text(given, expected)
    return bool(given == expected)


def _amounts(
    case: Case, stated: dict[str, Any], flags: tuple[str, ...]
) -> tuple[Decimal | None, ...] | None:
    """Each side's amount when this document joins an otherwise golden case, or None if blocked.

    Comparing the sides matters: the exposure is floored at zero, so it can match by accident.

    The document would be cleared only if the real engine can calculate with it and nothing about
    it was flagged.
    """
    cargo, port = (
        case.expected.get(name, (default, ""))[0]
        for name, default in (("cargo_ref", _CARGO), ("discharge_port", _PORT))
    )
    amendment = case.kind is VersionKind.AMENDMENT
    versions: dict[Role, list[VersionTerms]] = {
        role: [_version(f"golden-{role.value}", terms)]
        for role, terms in _golden(cargo, port).items()
    }
    document = _version(case.id, TermValues(**stated), flags, case.kind)
    versions[case.role] = [*versions[case.role], document] if amendment else [document]
    result = assess(
        CaseScope(cargo, port),
        {role: resolve_agreement(role, items) for role, items in versions.items()},
        _events(cargo, port),
    )
    calculated = result.status is AssessmentStatus.CALCULATED
    return tuple(leg.amount for leg in result.legs) if calculated else None


def _version(
    name: str,
    terms: TermValues,
    flags: tuple[str, ...] = (),
    kind: VersionKind = VersionKind.AGREEMENT,
) -> VersionTerms:
    return VersionTerms(
        document_id=name,
        label=name,
        kind=kind,
        accepted=True,
        amends_id="golden-sale" if kind is VersionKind.AMENDMENT else None,
        snapshot_id=name,
        terms=terms,
        evidence={field: (name,) for field, _ in terms.stated()},
        open_flags=flags,
    )


def _golden(cargo: str, port: str) -> dict[Role, TermValues]:
    def terms(rule: StartRule, late: Decimal | None) -> TermValues:
        return TermValues(
            Applicability.APPLICABLE, cargo, port, "USD", Decimal(20000), Decimal(36), rule,
            Decimal(6), late,
        )  # fmt: skip

    return {
        Role.PURCHASE: TermValues(Applicability.NOT_APPLICABLE, cargo, port),
        Role.CHARTER: terms(StartRule.NOR_DELAY_OR_DISCHARGE, None),
        Role.SALE: terms(StartRule.IDD_CONDITIONAL, Decimal(36)),
    }


def _events(cargo: str, port: str) -> EventInputs:
    return EventInputs(
        cargo_ref=cargo,
        discharge_port=port,
        nor_tendered=_NOR,
        idd_start=_NOR - timedelta(days=2),
        idd_end=_NOR - timedelta(minutes=1),
        discharge_commenced=_NOR + timedelta(hours=48),
        hoses_disconnected=_NOR + timedelta(hours=216),
        nor_validity=NorValidity.VALID,
        single_full_parcel=True,
        continuous_time=True,
        no_post_disconnection_delay=True,
    )
