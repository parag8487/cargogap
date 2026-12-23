"""The explanation is derived from the trace and never introduces its own figures."""

from decimal import Decimal

from app.domain.explain import explain, main_reason
from app.domain.laytime import CaseScope, assess
from app.domain.terms import Applicability, Role
from app.domain.versions import AgreementTerms

from .builders import CARGO, PORT, agreements, at, charter_terms, events, sale_terms

SCOPE = CaseScope(CARGO, PORT)


def text(terms: dict[Role, AgreementTerms] | None = None, **event_changes: object) -> str:
    return "\n".join(explain(SCOPE, terms or agreements(), events(**event_changes)))


def test_baseline_names_the_clock_difference_and_its_value() -> None:
    statement = text()

    assert "NOR was late" in statement
    assert "starts 30 h later" in statement
    assert "USD 25,000.00" in statement


def test_baseline_says_when_the_gap_closes() -> None:
    assert "at 10 Jan 2030 06:00 UTC (T+6 h), the modeled gap would be USD 0.00" in text()


def test_closing_condition_is_computed_not_assumed() -> None:
    different_rate = agreements(sale=sale_terms(daily_rate=Decimal("10000")))

    assert "the modeled gap would be USD 72,500.00" in text(different_rate)


def test_no_closing_condition_when_discharge_already_starts_both_clocks() -> None:
    assert "would be" not in text(discharge_commenced=at(4))


def test_multiple_drivers_are_listed_without_attributing_the_whole_gap_to_one() -> None:
    statement = text(
        agreements(sale=sale_terms(daily_rate=Decimal("18000"), allowed_hours=Decimal("48")))
    )

    assert "rates differ" in statement
    assert "allowed time differs" in statement
    assert "accounts for the full" not in statement


def test_equal_terms_are_described_as_equal() -> None:
    assert "same clock, allowance and rate" in text(agreements(sale=charter_terms()))


def test_negative_difference_is_not_described_as_profit() -> None:
    statement = text(agreements(sale=sale_terms(daily_rate=Decimal("30000"))))

    assert "exceeds" in statement
    assert "profit" not in statement


def test_sale_without_recovery_is_explained() -> None:
    statement = text(agreements(sale=sale_terms(applicability=Applicability.NOT_APPLICABLE)))

    assert "no discharge demurrage recovery under the sale" in statement


def test_blocked_inputs_have_no_explanation() -> None:
    assert explain(SCOPE, agreements(), events(nor_tendered=None)) == []


def reason(terms: dict[Role, AgreementTerms] | None = None, **event_changes: object) -> str | None:
    return main_reason(assess(SCOPE, terms or agreements(), events(**event_changes)))


def test_the_main_reason_is_one_sentence_of_the_explanation() -> None:
    no_recovery = agreements(sale=sale_terms(applicability=Applicability.NOT_APPLICABLE))

    assert reason() == (
        "The sale clock starts 30 h later than the charter clock. "
        "This alone accounts for the full USD 25,000.00."
    )
    for terms in (agreements(), no_recovery, agreements(sale=charter_terms())):
        assert reason(terms) in explain(SCOPE, terms, events())


def test_without_a_figure_there_is_no_reason() -> None:
    assert reason(hoses_disconnected=None) is None
