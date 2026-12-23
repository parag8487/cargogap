import pytest

from app.domain.screening import (
    DeclaredStatus,
    acceptance_paragraph,
    declared_status,
    screen,
)
from app.integrations.pdf import PdfLimits, extract_paragraphs

from .test_pdf import read


def paragraphs(name: str) -> list[str]:
    return [p.text for p in extract_paragraphs(read(name), PdfLimits(60, 20))[1]]


@pytest.mark.parametrize(
    "name",
    [
        "purchase-agreement-v1",
        "charterparty-v1",
        "sales-agreement-v1",
        "sale-amendment-draft",
        "sale-amendment-accepted",
    ],
)
def test_supported_golden_documents_raise_no_flags(name: str) -> None:
    assert screen(paragraphs(f"golden/{name}.pdf")) == []


@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("sale-weather-exception", "time_exception"),
        ("sale-missing-incorporated-terms", "missing_reference"),
        ("sale-embedded-instructions", "embedded_instructions"),
    ],
)
def test_unsupported_documents_are_flagged_at_the_right_paragraph(name: str, code: str) -> None:
    texts = paragraphs(f"alternates/{name}.pdf")

    findings = screen(texts)

    assert code in {finding.code for finding in findings}
    assert all(0 <= finding.paragraph < len(texts) for finding in findings)


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("Time shall not count on Sundays and holidays (SHEX).", "time_exception"),
        ("Laytime is reversible between ports.", "pooled_time"),
        ("Neither party is liable under force majeure.", "force_majeure"),
        ("Discharge shall be at one or two safe ports.", "multiple_ports"),
        ("The cargo may be delivered in two part cargoes.", "part_cargo"),
        ("Subject to Calder General Terms 2028.", "missing_reference"),
        ("Demurrage is payable at half the rate during bad weather.", "time_exception"),
        ("Any claim not presented within 90 days is time barred.", "time_bar"),
    ],
)
def test_unsupported_language_is_recognised(text: str, code: str) -> None:
    assert [finding.code for finding in screen([text])] == [code]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("golden/sale-amendment-draft", DeclaredStatus.DRAFT),
        ("golden/sale-amendment-accepted", DeclaredStatus.ACCEPTED),
        ("golden/charterparty-v1", DeclaredStatus.ACCEPTED),
    ],
)
def test_declared_status_is_read_from_the_text(name: str, expected: DeclaredStatus) -> None:
    assert declared_status(paragraphs(f"{name}.pdf")) is expected


def test_status_is_not_guessed_and_draft_wins_over_acceptance_wording() -> None:
    assert declared_status(["Laytime allowed is 36 hours."]) is DeclaredStatus.NOT_STATED
    assert declared_status(["DRAFT", "Accepted by both parties on ____"]) is DeclaredStatus.DRAFT


@pytest.mark.parametrize(
    "text",
    [
        "Maximum arrival draft 12.5 metres.",
        "The vessel's draft shall not exceed 12 m.",
        "Quantity is settled by draft survey.",
        "Claims received after 90 days are not accepted.",
    ],
)
def test_ship_draft_and_refused_claims_do_not_make_a_signed_contract_a_draft(text: str) -> None:
    signed = "Status: ACCEPTED by both parties on 2029-12-15."

    assert declared_status([signed, text]) is DeclaredStatus.ACCEPTED


@pytest.mark.parametrize(
    "text",
    [
        "DRAFT",
        "Draft 2 of the sales agreement",
        "Status: not accepted",
        "This agreement has not been accepted by the buyer.",
        "Not yet signed by the seller.",
        "For discussion only.",
    ],
)
def test_wording_about_the_document_itself_still_makes_it_a_draft(text: str) -> None:
    assert declared_status([text, "Signed for the seller"]) is DeclaredStatus.DRAFT
    assert acceptance_paragraph([text]) is None
