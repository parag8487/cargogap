"""Input that is odd but possible must be refused with a reason, never with a server error."""

import json

import pytest
from fastapi.testclient import TestClient

from .client import FIXTURES, CaseClient

NEW_CASE = {
    "label": "Awkward",
    "cargo_ref": "CG-001",
    "vessel": "MT Halden Crest",
    "discharge_port": "Port Meridian",
    "commodity": "Crude oil",
}
HEADINGS = "cargo_ref,discharge_port,event,timestamp,remark\n"


@pytest.mark.parametrize("field", list(NEW_CASE))
@pytest.mark.parametrize("character", ["\x00", "\x07", "\n"])
def test_control_characters_in_names_are_refused(
    client: TestClient, field: str, character: str
) -> None:
    response = client.post("/api/cases", json={**NEW_CASE, field: f"a{character}b"})

    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["field"] == field


def test_a_reason_may_have_lines_but_no_control_characters(sample: CaseClient) -> None:
    def decide(rationale: str) -> int:
        body = {
            "expected_revision": sample.detail()["revision"],
            "assessment_id": None,
            "disposition": "referred_claims",
            "rationale": rationale,
        }
        return sample.http.post(f"{sample.url}/decisions", json=body).status_code

    assert decide("First line.\x00") == 422
    assert decide("First line.\nSecond line.") == 201


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("sof.csv", HEADINGS + "CG-001,Port Meridian,nor_tendered,2030-01-10T00:00Z,a\x00b\n"),
        ("sof.csv", HEADINGS + "CG-001,Port Meridian,nor_tendered,9999-12-31T23:59-12:00,x\n"),
        ("sof.json", "[" * 20_000),
        ("sof.json", '[{"cargo_ref": ' + "9" * 5000 + "}]"),
        ("sof.csv", HEADINGS + '"' + "x" * 140_000 + '"'),
        (
            "sof.csv",
            HEADINGS
            + "CG-001,Port Meridian,nor_tendered,2030-01-10T00:00Z,x\n"
            + "CG-001,Port Meridian,nor_tendered,2030-01-11T00:00Z,x\n",
        ),
        (
            "sof.csv",
            HEADINGS
            + "CG-001,Port Meridian,nor_tendered,2030-01-10T00:00Z,x\n"
            + "CG-002,Port Meridian,hoses_disconnected,2030-01-19T00:00Z,x\n",
        ),
        ("sof.json", json.dumps({"events": 5})),
    ],
)
def test_unusable_statements_of_facts_are_refused(
    sample: CaseClient, filename: str, content: str
) -> None:
    response = sample.http.post(
        f"{sample.url}/events/import", files={"file": (filename, content.encode())}
    )

    assert response.status_code == 422


@pytest.mark.parametrize("time", ["9999-12-31T23:59-12:00", "2100-12-31T23:00Z"])
def test_a_scenario_at_the_edge_of_the_calendar_is_answered(sample: CaseClient, time: str) -> None:
    response = sample.http.post(
        f"{sample.url}/simulate", json={"events": {"nor_tendered": time, "idd_end": time}}
    )

    assert response.status_code in (200, 422)


@pytest.mark.parametrize("path", ["cases/garbage", "cases/{case}/documents/garbage"])
def test_an_address_that_cannot_exist_is_not_found(sample: CaseClient, path: str) -> None:
    response = sample.http.get("/api/" + path.format(case=sample.id))

    assert response.status_code == 404
    assert response.json()["error"]["fields"] == []


def test_an_unexpected_failure_keeps_the_error_format(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_: object) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr("app.api.routes.cases.list_cases", fail)
    quiet = TestClient(client.app, raise_server_exceptions=False, base_url=str(client.base_url))

    response = quiet.get("/api/cases")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret detail" not in response.text


def test_a_statement_with_old_macintosh_line_endings_is_read(sample: CaseClient) -> None:
    text = (FIXTURES / "golden/statement-of-facts.csv").read_text("utf-8").replace("\n", "\r")

    response = sample.http.post(
        f"{sample.url}/events/import", files={"file": ("sof.csv", text.encode())}
    )

    assert response.status_code == 201, response.text
