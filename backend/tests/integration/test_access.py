"""Authentication, workspace isolation, read-only mode and cross-site protection."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import Engine

from app.config import AuthMode, Settings
from app.main import create_app
from app.services.actor import Actor, parse_tokens

from .client import CaseClient
from .conftest import TEST_DATABASE, Seed, recreate, settings_for

TOKENS = "alpha-token=Reviewer A@desk-a; beta-token=Reviewer B@desk-b"


@pytest.fixture
def token_client(server: Engine, empty_template: str, tmp_path: Path) -> Iterator[TestClient]:
    recreate(server, TEST_DATABASE, empty_template)
    settings = settings_for(TEST_DATABASE, tmp_path, auth_mode=AuthMode.TOKEN, access_tokens=TOKENS)
    with TestClient(create_app(settings)) as client:
        yield client


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("headers", [{}, bearer("wrong"), {"Authorization": "alpha-token"}])
def test_token_mode_refuses_unknown_callers(
    token_client: TestClient, headers: dict[str, str]
) -> None:
    assert token_client.get("/api/cases", headers=headers).status_code == 401


def test_a_token_may_contain_equals_signs() -> None:
    assert parse_tokens("example-token==Reviewer A@desk-a") == [
        ("example-token=", Actor("Reviewer A", "desk-a"))
    ]


def test_each_workspace_sees_only_its_own_cases(token_client: TestClient) -> None:
    created = token_client.post("/api/samples/golden", headers=bearer("alpha-token")).json()

    own = token_client.get(f"/api/cases/{created['id']}", headers=bearer("alpha-token"))
    other = token_client.get(f"/api/cases/{created['id']}", headers=bearer("beta-token"))

    assert own.status_code == 200
    assert other.status_code == 404
    assert token_client.get("/api/cases", headers=bearer("beta-token")).json() == []


def test_the_reviewer_name_comes_from_the_token(token_client: TestClient) -> None:
    capabilities = token_client.get("/api/capabilities", headers=bearer("beta-token")).json()

    assert capabilities["reviewer"] == "Reviewer B"


def test_token_mode_cannot_start_without_tokens() -> None:
    with pytest.raises(ValidationError, match="CARGOGAP_ACCESS_TOKENS"):
        Settings(_env_file=None, auth_mode=AuthMode.TOKEN)  # type: ignore[call-arg]


def test_read_only_mode_allows_scenarios_but_no_changes(sample: CaseClient, seed: Seed) -> None:
    settings: Settings = sample.http.app.state.settings  # type: ignore[attr-defined]
    settings.read_only = True

    assert sample.simulate(discharge_commenced="2030-01-10T12:00Z")["uncovered_exposure"] == (
        "5000.00"
    )
    assert sample.upload("sale", "golden/sale-amendment-accepted.pdf").status_code == 403
    assert sample.http.post("/api/samples/golden?fresh=true").status_code == 403


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_writes_from_other_sites_are_refused(sample: CaseClient, site: str) -> None:
    response = sample.http.post(
        f"{sample.url}/simulate", json={"events": {}}, headers={"Sec-Fetch-Site": site}
    )

    assert response.status_code == 403


def test_unknown_hosts_are_refused(client: TestClient) -> None:
    assert client.get("/api/health", headers={"Host": "attacker.example"}).status_code == 400


def test_responses_carry_security_headers(client: TestClient) -> None:
    headers = client.get("/api/health").headers

    assert "default-src 'self'" in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"


def test_a_malformed_token_list_stops_the_application_from_starting(tmp_path: Path) -> None:
    settings = settings_for(
        TEST_DATABASE, tmp_path, auth_mode=AuthMode.TOKEN, access_tokens="alpha-token"
    )

    with pytest.raises(ValueError, match="token=name@workspace"):
        create_app(settings)


def test_a_huge_body_is_refused_before_it_is_read(sample: CaseClient) -> None:
    def body() -> Iterator[bytes]:
        yield b"0" * 1024

    declared = sample.http.post(
        f"{sample.url}/documents", content=b"", headers={"Content-Length": str(10**10)}
    )
    undeclared = sample.http.post(f"{sample.url}/documents", content=body())

    assert declared.status_code == 413
    assert undeclared.status_code == 411


def test_another_site_may_ask_whether_the_server_is_awake_and_nothing_else(
    client: TestClient,
) -> None:
    origin = {"Origin": "https://elsewhere.example"}

    assert client.get("/api/health", headers=origin).headers["access-control-allow-origin"] == "*"
    for path in ("/api/cases", "/api/capabilities"):
        assert "access-control-allow-origin" not in client.get(path, headers=origin).headers
