"""Requests that are well formed but do not fit the state of the case."""

import logging
import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import AuthMode, Settings
from app.integrations.sof import MAX_SOF_BYTES
from app.main import create_app

from .client import CaseClient


def code(response: object) -> str:
    return str(response.json()["error"]["code"])  # type: ignore[attr-defined]


def test_an_agreement_cannot_be_reviewed_as_an_amendment(sample: CaseClient) -> None:
    base = sample.documents("sale")[0]

    response = sample.review_version({**base, "kind": "amendment"}, "reject")

    assert (response.status_code, code(response)) == (422, "wrong_document_kind")


def test_a_version_can_only_replace_another_accepted_one_of_the_same_agreement(
    sample: CaseClient,
) -> None:
    other = sample.upload("sale", "alternates/sale-lower-rate.pdf").json()
    charter = sample.documents("charter")[0]["id"]

    for target in (other["id"], charter, str(uuid.uuid4())):
        response = sample.review_version(other, "accept", supersedes_id=target)
        assert response.status_code == 422
        assert response.json()["error"]["fields"][0]["field"] == "supersedes_id"


def test_withdrawing_a_replacement_brings_the_earlier_version_back(sample: CaseClient) -> None:
    first = sample.documents("sale")[0]
    second = sample.upload("sale", "alternates/sale-lower-rate.pdf").json()
    sample.extract(second["id"])
    sample.approve_candidate(second["id"])
    assert sample.review_version(second, "accept", supersedes_id=first["id"]).status_code == 200
    assert sample.calculate()["assessment"]["uncovered_exposure"] != "25000.00"

    assert sample.review_version(second, "reject").status_code == 200

    assert sample.blockers() == set()
    assert sample.calculate()["assessment"]["uncovered_exposure"] == "25000.00"


def test_terms_of_a_rejected_version_cannot_be_approved(sample: CaseClient) -> None:
    document = sample.upload("sale", "alternates/sale-lower-rate.pdf").json()
    sample.extract(document["id"])
    sample.review_version(document, "reject")

    assert sample.approve_candidate(document["id"]).status_code == 409


def test_events_are_confirmed_once(sample: CaseClient) -> None:
    proposed = sample.import_events("alternates/sof-start-t12.csv").json()["id"]

    assert sample.confirm_events(proposed).status_code == 200
    assert sample.confirm_events(proposed).status_code in (404, 409)


def test_the_risk_of_a_missing_result_cannot_be_accepted(sample: CaseClient) -> None:
    sample.use_events("alternates/sof-missing-disconnection.csv")
    body = {
        "expected_revision": sample.revision,
        "assessment_id": None,
        "disposition": "risk_accepted",
        "rationale": "Go ahead.",
    }

    response = sample.http.post(f"{sample.url}/decisions", json=body)

    assert (response.status_code, code(response)) == (409, "assessment_required")


def test_an_oversized_statement_of_facts_is_refused(sample: CaseClient) -> None:
    files = {"file": ("sof.csv", b"x" * (MAX_SOF_BYTES + 1))}

    assert sample.http.post(f"{sample.url}/events/import", files=files).status_code in (413, 422)


@pytest.mark.parametrize("page", [0, 2, 999])
def test_a_page_that_does_not_exist_is_refused(sample: CaseClient, page: int) -> None:
    document = sample.documents("sale")[0]["id"]

    response = sample.http.get(f"{sample.url}/documents/{document}/pages/{page}")

    assert (response.status_code, code(response)) == (422, "no_such_page")


def test_a_read_only_server_refuses_readings_and_descriptions(
    sample: CaseClient, settings: Settings
) -> None:
    read_only = create_app(settings.model_copy(update={"read_only": True}))
    document = sample.documents("sale")[0]["id"]

    with TestClient(read_only) as http:
        for path, body in (
            ("extract", {"document_id": document, "method": "pattern"}),
            ("explain", {}),
        ):
            assert http.post(f"{sample.url}/{path}", json=body).status_code == 403


def test_logs_hold_neither_tokens_nor_document_text(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    token = "example-token"
    app = create_app(
        settings.model_copy(
            update={
                "auth_mode": AuthMode.TOKEN,
                "access_tokens": type(settings.access_tokens)(f"{token}=Reviewer@desk"),
            }
        )
    )
    logger = logging.getLogger("cargogap")
    logger.addHandler(caplog.handler)
    try:
        with TestClient(app, headers={"Authorization": f"Bearer {token}"}) as http:
            case = CaseClient(http, http.post("/api/samples/golden").json()["id"])
            case.extract(case.documents("sale")[0]["id"])
    finally:
        logger.removeHandler(caplog.handler)

    logged = " ".join(str(record.__dict__) for record in caplog.records)
    assert "/api/samples/golden" in logged
    assert token not in logged
    assert "indicative discharge" not in logged


def test_a_database_that_does_not_answer_is_a_reason_to_try_again(settings: Settings) -> None:
    """The interface repeats a 503 by itself, so a visitor does not see a waking database."""
    asleep = settings.model_copy(
        update={"database_url": "postgresql+psycopg://cargogap@127.0.0.1:1/none"}
    )

    response = TestClient(create_app(asleep)).get("/api/cases")

    assert response.status_code == 503
    assert code(response) == "database_unavailable"
