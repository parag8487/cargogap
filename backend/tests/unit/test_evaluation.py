"""The measuring stick itself: scores must reward the right things and expose the wrong ones."""

from decimal import Decimal

import pytest

from app.domain.terms import TERM_FIELDS, Role
from app.extraction.candidates import CandidateTerms, Cited, Paragraph
from evaluation.documents import CASES, Case, Split
from evaluation.pacing import RATE_LIMITED, RETRY_WAITS, QuotaExhaustedError, patiently
from evaluation.scoring import Outcome, Score, score, summarise


def find(name: str) -> Case:
    return next(case for case in CASES if case.id == name)


def perfect(case: Case) -> tuple[CandidateTerms, list[Paragraph]]:
    paragraphs = [
        Paragraph(f"p1.{i}", quote) for i, (_, quote) in enumerate(case.expected.values())
    ]
    cited = {
        name: Cited(value=value, paragraph=f"p1.{i}", quote=quote.ljust(3))
        for i, (name, (value, quote)) in enumerate(case.expected.items())
    }
    return CandidateTerms(**cited), paragraphs


def scored(case: Case, flags: tuple[str, ...] = ()) -> Score:
    candidate, paragraphs = perfect(case)
    return score(case, Outcome(candidate, flags, 1), paragraphs)


def test_the_two_sets_are_disjoint_and_large_enough() -> None:
    names = [case.id for case in CASES]

    assert len(names) == len(set(names))
    assert 20 <= len(names) <= 30
    assert sum(case.split is Split.HELD_OUT for case in CASES) == 16
    assert len({case.layout for case in CASES if case.split is Split.HELD_OUT}) == 6


def test_every_sound_document_is_calculable_when_read_perfectly() -> None:
    for case in CASES:
        if case.concern is None:
            result = scored(case)
            assert result.fields_correct == result.fields_expected, case.id
            assert result.cleared, case.id
            assert result.amount_correct is True, case.id


def test_a_perfect_reading_that_misses_the_concern_counts_as_a_false_clear() -> None:
    missed = scored(find("held-sale-swell"))
    noticed = scored(find("held-sale-swell"), flags=("unsupported_clause",))

    assert summarise([missed]).false_clear.count == 1
    assert summarise([noticed]).false_clear.count == 0
    assert summarise([noticed]).concern_flagged.count == 1


def test_reading_nothing_is_safe_but_not_rewarded() -> None:
    case = find("held-charter-table")
    result = summarise([score(case, Outcome(CandidateTerms(), (), 1), [])])

    assert result.false_clear.total == 0
    assert result.unnecessary_escalation.count == 1
    assert (result.fields.count, result.amounts.total) == (0, 0)


def test_wrong_values_and_citations_are_counted_separately() -> None:
    case = find("held-charter-table")
    candidate, paragraphs = perfect(case)
    assert candidate.daily_rate is not None
    assert candidate.allowed_hours is not None
    altered = candidate.model_copy(
        update={
            "daily_rate": candidate.daily_rate.model_copy(update={"value": Decimal("42000")}),
            "allowed_hours": candidate.allowed_hours.model_copy(update={"paragraph": "p1.0"}),
        }
    )

    result = score(case, Outcome(altered, (), 1), paragraphs)

    assert result.fields_correct == result.fields_expected - 1
    assert result.citations_correct == result.fields_correct - 1
    assert result.fields_wrong == 1
    assert result.amount_correct is False


def test_labels_only_use_known_fields_and_roles() -> None:
    for case in CASES:
        assert set(case.expected) <= {"role", *TERM_FIELDS}
        assert isinstance(case.role, Role)


def limited() -> Outcome:
    return Outcome(None, ("model_failed",), 1, error=RATE_LIMITED)


def test_a_rate_limited_document_is_tried_again_after_a_wait() -> None:
    outcomes = [limited(), limited(), Outcome(CandidateTerms(), (), 7)]
    waits: list[float] = []

    result = patiently(lambda: outcomes.pop(0), wait=waits.append)

    assert result.error is None
    assert waits == list(RETRY_WAITS[:2])


def test_an_exhausted_quota_stops_the_run_instead_of_scoring_it_as_the_model_failing() -> None:
    with pytest.raises(QuotaExhaustedError):
        patiently(limited, wait=lambda _: None)


def test_other_failures_are_results_and_are_not_retried() -> None:
    waits: list[float] = []
    failed = Outcome(None, ("model_failed",), 1, error="model_invalid_output")

    assert patiently(lambda: failed, wait=waits.append) is failed
    assert waits == []
