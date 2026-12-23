"""The rule-based reader covers known phrasing and stays silent about everything else."""

from decimal import Decimal

import pytest

from app.domain.terms import Applicability, Role, StartRule
from app.extraction.candidates import (
    CandidateTerms,
    Paragraph,
    value_appears_in,
    verify_citations,
)
from app.extraction.patterns import read_terms
from app.integrations.pdf import PdfLimits, extract_paragraphs

from .test_pdf import read


def load(name: str) -> list[Paragraph]:
    _, paragraphs = extract_paragraphs(read(name), PdfLimits(60, 20))
    return [Paragraph(ref=f"p{p.page}.{p.ordinal}", text=p.text) for p in paragraphs]


def values(candidate: CandidateTerms) -> dict[str, object]:
    return {name: cited.value for name, cited in candidate.cited()}


def test_charterparty_terms() -> None:
    assert values(read_terms(load("golden/charterparty-v1.pdf"))) == {
        "role": Role.CHARTER,
        "applicability": Applicability.APPLICABLE,
        "cargo_ref": "CG-001",
        "discharge_port": "Port Meridian",
        "currency": "USD",
        "daily_rate": Decimal("20000"),
        "allowed_hours": Decimal("36"),
        "start_rule": StartRule.NOR_DELAY_OR_DISCHARGE,
        "nor_delay_hours": Decimal("6"),
    }


def test_sale_terms_distinguish_in_window_and_late_delays() -> None:
    found = values(read_terms(load("golden/sales-agreement-v1.pdf")))

    assert found["role"] is Role.SALE
    assert found["start_rule"] is StartRule.IDD_CONDITIONAL
    assert found["nor_delay_hours"] == Decimal("6")
    assert found["late_nor_delay_hours"] == Decimal("36")


def test_purchase_is_not_applicable_at_discharge() -> None:
    found = values(read_terms(load("golden/purchase-agreement-v1.pdf")))

    assert found["role"] is Role.PURCHASE
    assert found["applicability"] is Applicability.NOT_APPLICABLE
    assert "daily_rate" not in found


@pytest.mark.parametrize("name", ["sale-amendment-draft", "sale-amendment-accepted"])
def test_amendment_states_only_what_it_changes(name: str) -> None:
    found = values(read_terms(load(f"golden/{name}.pdf")))

    assert found["late_nor_delay_hours"] == Decimal("6")
    assert not {"daily_rate", "allowed_hours", "currency", "applicability"} & found.keys()


def test_missing_incorporated_terms_leave_the_start_rule_empty() -> None:
    found = values(read_terms(load("alternates/sale-missing-incorporated-terms.pdf")))

    assert not {"start_rule", "nor_delay_hours", "late_nor_delay_hours"} & found.keys()


def test_every_citation_quotes_its_paragraph() -> None:
    paragraphs = load("golden/sales-agreement-v1.pdf")
    candidate = read_terms(paragraphs)

    verified, rejected = verify_citations(candidate, paragraphs)

    assert rejected == []
    assert verified == candidate


def test_citations_that_do_not_match_the_page_are_dropped() -> None:
    paragraphs = load("golden/charterparty-v1.pdf")
    candidate = read_terms(paragraphs)
    assert candidate.daily_rate is not None
    assert candidate.allowed_hours is not None
    forged = candidate.model_copy(
        update={
            "daily_rate": candidate.daily_rate.model_copy(update={"quote": "USD 99,000 per day"}),
            "allowed_hours": candidate.allowed_hours.model_copy(update={"paragraph": "p9.9"}),
        }
    )

    verified, rejected = verify_citations(forged, paragraphs)

    assert verified.daily_rate is None
    assert verified.allowed_hours is None
    assert len(rejected) == 2


@pytest.mark.parametrize(
    "text",
    [
        "If the vessel is kept at the discharge port longer than 48 hours, you will pay.",
        "All delay to the ship at the discharge port is for our account.",
    ],
)
def test_ordinary_words_after_discharge_port_are_not_taken_for_its_name(text: str) -> None:
    assert read_terms([Paragraph("p1.1", text)]).discharge_port is None


@pytest.mark.parametrize(
    "text",
    [
        "Laytime allowed shall run from 2400 hours",
        "Time allowed for discharge is 36.125 hours.",
        "Demurrage is payable at USD 25,000,000 per day.",
        "DISCHARGE PORT " + " ".join(["MERIDIAN"] * 90),
        "Laytime allowed to begin at 0600 hours",
    ],
)
def test_text_with_unusable_values_is_read_without_them(text: str) -> None:
    found = values(read_terms([Paragraph("p1.1", text)]))

    assert "allowed_hours" not in found
    assert "daily_rate" not in found


def test_a_loading_port_rate_does_not_make_demurrage_apply_at_discharge() -> None:
    text = "Demurrage at the loading port at USD 20,000 per day is for the seller's account."

    assert "applicability" not in values(read_terms([Paragraph("p1.1", text)]))


def test_numbers_in_words_are_recognised_up_to_ninety_nine() -> None:
    assert value_appears_in(Decimal(96), "ninety-six hours")
    assert value_appears_in(Decimal(84), "eighty four running hours")
