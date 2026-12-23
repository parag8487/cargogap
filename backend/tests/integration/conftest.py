"""Integration fixtures: a real Postgres database, cloned from a migrated template for each test."""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from shutil import copytree

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, text

from app.config import REPOSITORY_ROOT, Settings
from app.main import create_app

from .client import CaseClient

SERVER_URL = make_url(
    os.environ.get(
        "CARGOGAP_TEST_DATABASE_URL",
        "postgresql+psycopg://cargogap:cargogap-test@127.0.0.1:15433/cargogap",
    )
)
#: Each parallel worker owns a database, so tests never see each other's rows.
TEST_DATABASE = f"cargogap_test_{os.environ.get('PYTEST_XDIST_WORKER', 'main')}"


EMPTY_TEMPLATE = f"{TEST_DATABASE}_empty"
SEEDED_TEMPLATE = f"{TEST_DATABASE}_seeded"


@dataclass(frozen=True)
class Seed:
    """The sample case as the real endpoint created it, ready to be cloned."""

    data_dir: Path
    case_id: str


def url_for(database: str) -> str:
    return SERVER_URL.set(database=database).render_as_string(hide_password=False)


def alembic_config(database: str) -> Config:
    config = Config(str(REPOSITORY_ROOT / "backend" / "alembic.ini"))
    config.attributes["database_url"] = url_for(database)
    return config


def settings_for(database: str, data_dir: Path, **changes: object) -> Settings:
    values: dict[str, object] = {
        "database_url": url_for(database),
        "data_dir": data_dir,
        "llm_provider": None,
        "llm_model": None,
        "llm_api_key": None,
        "allowed_hosts": "testserver",
        **changes,
    }
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


def recreate(server: Engine, database: str, template: str = "template0") -> None:
    with server.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {database} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {database} TEMPLATE {template}"))


@pytest.fixture(scope="session")
def server() -> Iterator[Engine]:
    """A maintenance connection that owns this worker's databases and drops them afterwards."""
    server = create_engine(SERVER_URL, isolation_level="AUTOCOMMIT")
    yield server
    with server.connect() as connection:
        for database in (TEST_DATABASE, SEEDED_TEMPLATE, EMPTY_TEMPLATE):
            connection.execute(text(f"DROP DATABASE IF EXISTS {database} WITH (FORCE)"))
    server.dispose()


@pytest.fixture(scope="session")
def empty_template(server: Engine) -> str:
    recreate(server, EMPTY_TEMPLATE)
    command.upgrade(alembic_config(EMPTY_TEMPLATE), "head")
    return EMPTY_TEMPLATE


@pytest.fixture(scope="session")
def seed(server: Engine, empty_template: str, tmp_path_factory: pytest.TempPathFactory) -> Seed:
    recreate(server, SEEDED_TEMPLATE, empty_template)
    data_dir = tmp_path_factory.mktemp("seed")
    with TestClient(create_app(settings_for(SEEDED_TEMPLATE, data_dir))) as client:
        response = client.post("/api/samples/golden")
    assert response.status_code == 201, response.text
    return Seed(data_dir, response.json()["id"])


@pytest.fixture
def settings(request: pytest.FixtureRequest, server: Engine, tmp_path: Path) -> Settings:
    """A fresh database per test: a clone of the seeded one when the test uses the sample."""
    data_dir = tmp_path / "data"
    if "sample" in request.fixturenames:
        copytree(request.getfixturevalue("seed").data_dir, data_dir)
        recreate(server, TEST_DATABASE, SEEDED_TEMPLATE)
    else:
        recreate(server, TEST_DATABASE, request.getfixturevalue("empty_template"))
    return settings_for(TEST_DATABASE, data_dir)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture
def sample(client: TestClient, seed: Seed) -> CaseClient:
    return CaseClient(client, seed.case_id)
