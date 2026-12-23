"""Guest mode: a public address where every browser gets its own private, limited workspace."""

import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.config import AuthMode, StorageMode
from app.main import create_app
from app.persistence.models import Case, StoredFile
from app.services.guests import COOKIE, purge_guests

from .client import CaseClient
from .conftest import TEST_DATABASE, settings_for

Visitor = Callable[[], TestClient]


@pytest.fixture
def visitor(client: TestClient, tmp_path: Path) -> Iterator[Visitor]:
    """Open the hosted application in a new browser. ``client`` empties the database first."""
    settings = settings_for(
        TEST_DATABASE,
        tmp_path / "unused",
        auth_mode=AuthMode.GUEST,
        storage=StorageMode.DATABASE,
        frontend_dir=_built_page(tmp_path),
        guest_max_cases=2,
        guest_max_bytes=30_000,
    )
    app = create_app(settings)
    browsers: list[TestClient] = []

    def open_browser() -> TestClient:
        browser = TestClient(app)
        browser.__enter__()
        browsers.append(browser)
        assert browser.get("/").status_code == 200
        return browser

    yield open_browser
    for browser in browsers:
        browser.__exit__(None, None, None)


def _built_page(folder: Path) -> Path:
    (folder / "assets").mkdir()
    (folder / "index.html").write_text("<!doctype html><title>CargoGap</title>", "utf-8")
    return folder


def load(browser: TestClient, *, fresh: bool = False) -> CaseClient:
    response = browser.post(f"/api/samples/golden?fresh={str(fresh).lower()}")
    assert response.status_code == 201, response.text
    return CaseClient(browser, response.json()["id"])


def test_two_browsers_never_see_each_other(visitor: Visitor) -> None:
    first, second = visitor(), visitor()
    case = load(first)

    assert case.detail()["assessment"]["uncovered_exposure"] == "25000.00"
    assert second.get("/api/cases").json() == []
    assert second.get(case.url).status_code == 404
    document = case.documents("sale")[0]["id"]
    assert second.get(f"{case.url}/documents/{document}/file").status_code == 404


def test_a_returning_browser_keeps_its_work(visitor: Visitor) -> None:
    browser = visitor()
    case = load(browser)

    page = browser.get("/")

    assert "set-cookie" not in page.headers
    assert [item["id"] for item in browser.get("/api/cases").json()] == [case.id]


def test_the_cookie_cannot_be_read_by_scripts_and_is_secure_behind_https(visitor: Visitor) -> None:
    browser = visitor()
    browser.cookies.clear()

    header = browser.get("/", headers={"X-Forwarded-Proto": "https"}).headers["set-cookie"]

    assert header.startswith(f"{COOKIE}=")
    assert "HttpOnly" in header
    assert "Secure" in header
    assert "samesite=lax" in header.lower()


@pytest.mark.parametrize(
    "cookie", [None, "short", "x" * 500, "../../etc/passwd-aaaaaaaaaaaaaaaaaaa"]
)
def test_without_a_usable_cookie_nothing_is_served(visitor: Visitor, cookie: str | None) -> None:
    browser = visitor()
    browser.cookies.clear()
    if cookie:
        browser.cookies.set(COOKIE, cookie)

    response = browser.get("/api/cases")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "guest_cookie_missing"


def test_documents_survive_a_new_server_with_an_empty_disk(visitor: Visitor) -> None:
    case = load(visitor())
    document = case.documents("charter")[0]["id"]
    settings = case.http.app.state.settings  # type: ignore[attr-defined]

    with TestClient(create_app(settings), cookies=case.http.cookies) as restarted:
        original = restarted.get(f"{case.url}/documents/{document}/file")
        page = restarted.get(f"{case.url}/documents/{document}/pages/1")

    assert original.content.startswith(b"%PDF-")
    assert page.headers["content-type"] == "image/png"


def test_a_guest_cannot_fill_the_server(visitor: Visitor) -> None:
    browser = visitor()
    load(browser)
    case = load(browser, fresh=True)

    refused = browser.post("/api/samples/golden?fresh=true")
    assert refused.status_code == 429
    assert "2 cases" in refused.json()["error"]["message"]

    too_much = case.upload("sale", "alternates/sale-long.pdf")
    assert too_much.status_code == 429
    assert too_much.json()["error"]["code"] == "guest_storage_full"


def test_the_sample_is_read_before_the_first_visitor_asks_for_it(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    release, finished = threading.Event(), []
    run = subprocess.run

    def held(arguments: list[str], **options: Any) -> subprocess.CompletedProcess[bytes]:
        assert release.wait(20)
        completed = run(arguments, **options)
        finished.append(arguments[3])
        return completed

    monkeypatch.setattr(subprocess, "run", held)
    settings = settings_for(
        TEST_DATABASE,
        tmp_path / "unused",
        auth_mode=AuthMode.GUEST,
        storage=StorageMode.DATABASE,
        frontend_dir=_built_page(tmp_path),
        pdf_timeout_seconds=19,  # Answers are kept for each limit, so other tests left none here.
    )

    with TestClient(create_app(settings)) as browser:
        assert browser.get("/").status_code == 200, "the page must not wait for the files"
        release.set()
        deadline = time.monotonic() + 30
        while len(finished) < 10 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert sorted(finished) == ["extract"] * 5 + ["render"] * 5

        case = load(browser)
        document = case.documents("charter")[0]["id"]
        assert browser.get(f"{case.url}/documents/{document}/pages/1").status_code == 200

    assert len(finished) == 10


def test_the_interface_arrives_small_and_is_downloaded_once(
    visitor: Visitor, tmp_path: Path
) -> None:
    script = "console.log('a long script');" * 200
    (tmp_path / "assets" / "index-abc.js").write_text(script, "utf-8")

    response = visitor().get("/assets/index-abc.js", headers={"Accept-Encoding": "gzip"})

    assert response.text == script
    assert response.headers["content-encoding"] == "gzip"
    assert int(response.headers["content-length"]) < len(script) / 10
    # The name changes with the content, so a browser never has to ask for the same name again.
    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"


def test_capabilities_tell_a_guest_how_long_work_is_kept(visitor: Visitor) -> None:
    capabilities = visitor().get("/api/capabilities").json()

    assert capabilities["guest_days"] == 7
    assert capabilities["reviewer"] == "Guest reviewer"


def test_only_abandoned_guest_work_is_deleted(visitor: Visitor, client: TestClient) -> None:
    old, recent = load(visitor()), load(visitor())
    decision = {
        "expected_revision": old.revision,
        "assessment_id": old.detail()["assessment"]["id"],
        "disposition": "referred_claims",
        "rationale": "Claims should see this.",
    }
    assert old.http.post(f"{old.url}/decisions", json=decision).status_code == 201
    local = client.post("/api/samples/golden").json()["id"]
    state = old.http.app.state  # type: ignore[attr-defined]
    long_ago = datetime.now(UTC) - timedelta(days=8)
    with state.session_factory() as session:
        session.execute(
            update(Case).where(Case.id.in_([old.id, local])).values(updated_at=long_ago)
        )
        session.commit()
        assert purge_guests(session, state.store, keep_days=7) == 1

        assert set(map(str, session.scalars(select(Case.id)))) == {recent.id, local}
        kept = session.scalars(select(StoredFile.key)).all()
        assert kept
        assert all(key.startswith(recent.id) for key in kept)
        assert session.scalar(select(func.count()).select_from(StoredFile)) == 4


@pytest.mark.parametrize("stays_awake", [True, False])
def test_abandoned_work_is_also_deleted_while_nobody_visits(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stays_awake: bool
) -> None:
    """The regular query keeps the host's database awake, so a server that may sleep skips it."""
    monkeypatch.setattr("app.main._TIDY_SECONDS", 0.05)
    settings = settings_for(
        TEST_DATABASE,
        tmp_path / "unused",
        auth_mode=AuthMode.GUEST,
        storage=StorageMode.DATABASE,
        frontend_dir=_built_page(tmp_path),
        database_pool=stays_awake,
    )
    with TestClient(create_app(settings)) as browser:
        browser.get("/")
        case = load(browser)
        with browser.app.state.session_factory() as session:  # type: ignore[attr-defined]
            long_ago = datetime.now(UTC) - timedelta(days=8)
            session.execute(update(Case).where(Case.id == case.id).values(updated_at=long_ago))
            session.commit()

        deadline = time.monotonic() + (10 if stays_awake else 1)
        while browser.get(case.url).status_code == 200 and time.monotonic() < deadline:
            time.sleep(0.05)

        assert browser.get(case.url).status_code == (404 if stays_awake else 200)
