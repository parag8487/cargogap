"""The downloadable statement repeats the stored result and is safe to open in a spreadsheet."""

import csv
import io

from .client import CaseClient


def download(sample: CaseClient, assessment_id: str, kind: str) -> str:
    response = sample.http.get(
        f"{sample.url}/assessments/{assessment_id}/export", params={"format": kind}
    )
    assert response.status_code == 200, response.text
    assert "attachment" in response.headers["content-disposition"]
    return response.text


def test_csv_statement_foots_and_names_its_inputs(sample: CaseClient) -> None:
    run = sample.detail()["assessment"]

    rows = list(csv.reader(io.StringIO(download(sample, run["id"], "csv"))))
    lines = {row[0]: row[1:] for row in rows if row}

    assert lines["Item"] == ["Charterparty", "Sales agreement"]
    assert lines["Chargeable hours"] == ["174", "144"]
    assert lines["Amount USD"] == ["145000.00", "120000.00"]
    assert lines["Potential uncovered exposure USD"][0] == "25000.00"
    assert lines["Purchase agreement"][0] == "Excluded: no discharge demurrage recovery"
    assert lines["Rule version"][0] == "laytime-1.0.0"
    assert any("Not a loss" in cell for row in rows for cell in row)


def test_a_superseded_result_can_still_be_exported_and_says_so(sample: CaseClient) -> None:
    old = sample.detail()["assessment"]["id"]
    sample.use_events("alternates/sof-start-t12.csv")
    sample.calculate()

    text = download(sample, old, "csv")

    assert "Out of date" in text
    assert "25000.00" in text


def test_json_export_is_the_stored_assessment(sample: CaseClient) -> None:
    run = sample.detail()["assessment"]
    response = sample.http.get(f"{sample.url}/assessments/{run['id']}/export?format=json")

    assert response.json() == run


def test_text_that_looks_like_a_formula_is_neutralised(client: object, sample: CaseClient) -> None:
    from app.services.export import safe_cell

    assert safe_cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert safe_cell("@cmd") == "'@cmd"
    assert safe_cell("CG-001") == "CG-001"


def test_exports_are_scoped_to_their_case(sample: CaseClient) -> None:
    run = sample.detail()["assessment"]["id"]
    other = sample.http.post("/api/samples/golden?fresh=true").json()["id"]

    response = sample.http.get(f"/api/cases/{other}/assessments/{run}/export?format=csv")

    assert response.status_code == 404
