import pytest
from fastapi.testclient import TestClient

from .client import FIXTURES, CaseClient


@pytest.fixture
def case(client: TestClient) -> CaseClient:
    response = client.post(
        "/api/cases",
        json={
            "label": "Working case",
            "cargo_ref": "CG-001",
            "vessel": "MT Halden Crest",
            "discharge_port": "Port Meridian",
            "commodity": "Crude oil",
        },
    )
    assert response.status_code == 201, response.text
    return CaseClient(client, response.json()["id"])


def test_new_case_says_what_is_missing(case: CaseClient) -> None:
    assert case.blockers() == {"agreement_missing", "events_missing"}


def test_duplicate_case_label_is_refused(case: CaseClient) -> None:
    body = {
        "label": "Working case",
        "cargo_ref": "CG-1",
        "vessel": "V",
        "discharge_port": "P",
        "commodity": "C",
    }
    assert case.http.post("/api/cases", json=body).status_code == 409


def test_upload_stores_the_pdf_and_its_paragraphs(case: CaseClient) -> None:
    response = case.upload("charter", "golden/charterparty-v1.pdf")

    assert response.status_code == 201
    document = response.json()
    assert document["status"] == "draft"
    assert document["declared_status"] == "accepted"
    detail = case.http.get(f"{case.url}/documents/{document['id']}").json()
    assert any("36 running hours" in span["text"] for span in detail["spans"])
    original = case.http.get(f"{case.url}/documents/{document['id']}/file")
    assert original.content == (FIXTURES / "golden/charterparty-v1.pdf").read_bytes()
    page = case.http.get(f"{case.url}/documents/{document['id']}/pages/1")
    assert page.headers["content-type"] == "image/png"


@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("not-a-pdf", "not_a_pdf"),
        ("sale-truncated", "damaged_pdf"),
        ("sale-encrypted", "encrypted_pdf"),
        ("sale-scanned", "no_text_layer"),
    ],
)
def test_unusable_uploads_are_refused_and_leave_nothing_behind(
    case: CaseClient, name: str, code: str
) -> None:
    response = case.upload("sale", f"alternates/{name}.pdf")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == code
    assert case.documents("sale") == []
    data_dir = case.http.app.state.settings.data_dir  # type: ignore[attr-defined]
    assert [p for p in data_dir.rglob("*") if p.is_file()] == []


def test_the_same_file_cannot_be_filed_twice_in_a_case(case: CaseClient) -> None:
    first = case.upload("sale", "golden/sales-agreement-v1.pdf").json()

    response = case.upload("sale", "golden/sales-agreement-v1.pdf")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "duplicate_document"
    assert first["label"] in response.json()["error"]["message"]


def test_oversized_upload_is_refused(case: CaseClient) -> None:
    limit = case.http.app.state.settings.max_upload_bytes  # type: ignore[attr-defined]
    response = case.http.post(
        f"{case.url}/documents",
        data={"role": "sale", "kind": "agreement"},
        files={"file": ("big.pdf", b"%PDF-" + b"0" * limit, "application/pdf")},
    )

    assert response.status_code == 413


def test_hostile_filename_is_reduced_to_a_plain_name(case: CaseClient) -> None:
    source = (FIXTURES / "golden/charterparty-v1.pdf").read_bytes()
    response = case.http.post(
        f"{case.url}/documents",
        data={"role": "charter", "kind": "agreement"},
        files={"file": ("..\\..\\etc/passwd.pdf", source, "application/pdf")},
    )

    assert response.status_code == 201
    assert response.json()["filename"] == "passwd.pdf"


def test_amendment_needs_a_base_agreement(case: CaseClient) -> None:
    response = case.upload("sale", "golden/sale-amendment-draft.pdf", kind="amendment")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "base_agreement_missing"


def test_document_filed_under_the_wrong_agreement_is_flagged(case: CaseClient) -> None:
    document = case.upload("sale", "golden/charterparty-v1.pdf").json()

    assert "role_mismatch" in {flag["code"] for flag in document["flags"]}


def test_a_document_cannot_be_read_through_another_case(
    case: CaseClient, sample: CaseClient
) -> None:
    foreign = sample.documents("sale")[0]["id"]

    for path in ("", "/file", "/pages/1"):
        assert case.http.get(f"{case.url}/documents/{foreign}{path}").status_code == 404


def test_full_manual_workflow_reaches_the_golden_figures(case: CaseClient) -> None:
    case.add_reviewed("purchase", "golden/purchase-agreement-v1.pdf")
    case.add_reviewed("charter", "golden/charterparty-v1.pdf")
    case.add_reviewed("sale", "golden/sales-agreement-v1.pdf")
    assert case.blockers() == {"events_missing"}
    case.use_events("golden/statement-of-facts.csv")

    result = case.calculate()

    assert result["status"] == "calculated"
    assert result["assessment"]["uncovered_exposure"] == "25000.00"


@pytest.mark.parametrize(
    ("role", "path", "code"),
    [
        ("sale", "alternates/sale-wrong-cargo.pdf", "cargo_mismatch"),
        ("charter", "alternates/charter-wrong-port.pdf", "port_mismatch"),
        ("sale", "alternates/sale-missing-incorporated-terms.pdf", "unsupported_clause"),
        ("sale", "alternates/sale-weather-exception.pdf", "unsupported_clause"),
        ("sale", "alternates/sale-embedded-instructions.pdf", "unsupported_clause"),
    ],
)
def test_unsupported_documents_block_the_calculation(
    case: CaseClient, role: str, path: str, code: str
) -> None:
    golden = {
        "purchase": "golden/purchase-agreement-v1.pdf",
        "charter": "golden/charterparty-v1.pdf",
        "sale": "golden/sales-agreement-v1.pdf",
    }
    for name, default in golden.items():
        case.add_reviewed(name, path if name == role else default)
    case.use_events("golden/statement-of-facts.csv")

    result = case.calculate()

    assert result["status"] == "blocked"
    assert result["assessment"] is None
    assert code in {blocker["code"] for blocker in result["blockers"]}


@pytest.mark.parametrize(
    ("sale", "events", "gap"),
    [
        ("alternates/sale-equal-terms.pdf", "golden/statement-of-facts.csv", "0.00"),
        ("alternates/sale-lower-rate.pdf", "golden/statement-of-facts.csv", "37000.00"),
        ("golden/sales-agreement-v1.pdf", "golden/statement-of-facts.json", "25000.00"),
        ("golden/sales-agreement-v1.pdf", "alternates/sof-start-t12.csv", "5000.00"),
        ("golden/sales-agreement-v1.pdf", "alternates/sof-start-t4.csv", "0.00"),
        ("golden/sales-agreement-v1.pdf", "alternates/sof-short-discharge.csv", "6666.67"),
        ("golden/sales-agreement-v1.pdf", "alternates/sof-in-window-nor.csv", "0.00"),
    ],
)
def test_alternative_files_give_their_expected_gap(
    case: CaseClient, sale: str, events: str, gap: str
) -> None:
    case.add_reviewed("purchase", "golden/purchase-agreement-v1.pdf")
    case.add_reviewed("charter", "golden/charterparty-v1.pdf")
    case.add_reviewed("sale", sale)
    case.use_events(events)

    assert case.calculate()["assessment"]["uncovered_exposure"] == gap


@pytest.mark.parametrize("damage", ["missing", "altered"])
def test_a_stored_document_that_changed_is_never_served(sample: CaseClient, damage: str) -> None:
    document = sample.documents("sale")[0]["id"]
    folder = sample.http.app.state.settings.data_dir  # type: ignore[attr-defined]
    stored = folder / sample.id / f"{document}.pdf"
    if damage == "missing":
        stored.unlink()
    else:
        stored.write_bytes(stored.read_bytes() + b" ")

    for path in ("file", "pages/1"):
        response = sample.http.get(f"{sample.url}/documents/{document}/{path}")
        assert response.status_code == 500
        assert response.json()["error"]["code"] == "document_unavailable"
