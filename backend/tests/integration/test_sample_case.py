"""The seeded case: real files, real parsing, real database, engine-calculated figures."""

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.errors import ConflictError
from app.persistence.models import Case
from app.services.assessments import calculate

from .client import FIXTURES, CaseClient


def test_sample_calculates_the_golden_figures(sample: CaseClient) -> None:
    assessment = sample.detail()["assessment"]

    assert assessment["outgoing_amount"] == "145000.00"
    assert assessment["incoming_amount"] == "120000.00"
    assert assessment["signed_difference"] == "25000.00"
    assert assessment["uncovered_exposure"] == "25000.00"
    assert assessment["stale_at"] is None
    assert assessment["trace"]["reason"].startswith("The sale clock starts 30 h later")


def test_the_amendment_that_closes_the_gap_comes_with_the_sample(client: TestClient) -> None:
    response = client.get("/api/samples/golden/amendment")

    assert response.headers["content-type"] == "application/pdf"
    assert response.content == (FIXTURES / "golden/sale-amendment-accepted.pdf").read_bytes()


def test_sample_is_labelled_and_attributed_as_pre_reviewed(sample: CaseClient) -> None:
    detail = sample.detail()
    sale = sample.documents("sale")[0]

    assert detail["mode"] == "sample"
    assert sale["approved"]["origin"] == "sample"
    assert all(e["origin"] == "sample" for e in sale["approved"]["evidence"].values())


def test_every_operative_value_cites_text_that_exists_in_its_document(sample: CaseClient) -> None:
    for agreement in sample.detail()["agreements"]:
        for field, term in agreement["operative"].items():
            document = sample.http.get(f"{sample.url}/documents/{term['document_id']}").json()
            spans = {span["id"]: span["text"] for span in document["spans"]}
            assert term["evidence"]["text"] == spans[term["evidence"]["span_id"]], field


def test_loading_the_sample_again_reuses_it_and_fresh_makes_a_copy(client: TestClient) -> None:
    first = client.post("/api/samples/golden").json()
    again = client.post("/api/samples/golden")
    fresh = client.post("/api/samples/golden?fresh=true")

    assert again.status_code == 200
    assert again.json()["id"] == first["id"]
    assert fresh.status_code == 201
    assert fresh.json()["label"] != first["label"]


@pytest.mark.parametrize(
    ("events", "gap"),
    [
        ({"discharge_commenced": "2030-01-10T12:00Z"}, "5000.00"),
        ({"discharge_commenced": "2030-01-10T04:00Z"}, "0.00"),
        ({"hoses_disconnected": "2030-01-12T02:00Z"}, "6666.67"),
        ({"idd_end": "2030-01-10T23:59Z"}, "0.00"),
    ],
)
def test_scenarios_use_the_engine_and_change_nothing(
    sample: CaseClient, events: dict[str, str], gap: str
) -> None:
    before = sample.detail()

    result = sample.simulate(**events)

    assert result["status"] == "calculated"
    assert result["uncovered_exposure"] == gap
    assert result["baseline_exposure"] == "25000.00"
    assert sample.detail() == before


def test_removing_an_event_in_a_scenario_blocks_with_a_specific_request(
    sample: CaseClient,
) -> None:
    result = sample.simulate(hoses_disconnected=None)

    assert result["status"] == "blocked"
    assert result["uncovered_exposure"] is None
    assert [b["field"] for b in result["blockers"]] == ["hoses_disconnected"]


def test_malformed_scenario_time_is_a_field_error(sample: CaseClient) -> None:
    response = sample.http.post(
        f"{sample.url}/simulate", json={"events": {"discharge_commenced": "12/01/2030 00:00"}}
    )

    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["field"] == "discharge_commenced"


def test_state_survives_a_new_application_process(sample: CaseClient) -> None:
    from app.config import Settings
    from app.main import create_app

    settings: Settings = sample.http.app.state.settings  # type: ignore[attr-defined]
    with TestClient(create_app(settings)) as restarted:
        assert CaseClient(restarted, sample.id).detail() == sample.detail()


def test_samples_loaded_at_the_same_moment_do_not_collide(client: TestClient) -> None:
    with ThreadPoolExecutor(3) as pool:
        responses = list(
            pool.map(lambda _: client.post("/api/samples/golden?fresh=true"), range(3))
        )

    assert [response.status_code for response in responses] == [201, 201, 201]
    assert len({response.json()["label"] for response in responses}) == 3


def test_nobody_sees_a_sample_until_all_of_it_is_there(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sessions = client.app.state.session_factory  # type: ignore[attr-defined]
    seen: list[int | None] = []

    def spy(*arguments: Any) -> Any:
        with sessions() as other:
            seen.append(other.scalar(select(func.count()).select_from(Case)))
        return calculate(*arguments)

    monkeypatch.setattr("app.services.sample.calculate", spy)

    assert client.post("/api/samples/golden").status_code == 201
    assert seen == [0]
    assert len(client.get("/api/cases").json()) == 1


def test_a_sample_that_fails_halfway_leaves_nothing_behind(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_: Any) -> None:
        raise ConflictError("stale_revision", "Simulated.")

    monkeypatch.setattr("app.services.sample.calculate", fail)

    assert client.post("/api/samples/golden").status_code == 409
    assert client.get("/api/cases").json() == []
    data_dir = client.app.state.settings.data_dir  # type: ignore[attr-defined]
    assert list(data_dir.rglob("*.pdf")) == []
