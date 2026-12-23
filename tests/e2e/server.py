"""Start the real application on an empty database for browser tests.

The built interface, the API, Postgres and the PDF worker are all the shipped ones.
Usage: server.py <port> [local|token|read-only]
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import uvicorn  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import create_engine, make_url, text  # noqa: E402

from app.config import AuthMode, Settings, StorageMode  # noqa: E402
from app.integrations.pdf import PdfLimits  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.actor import LOCAL_WORKSPACE, Actor  # noqa: E402
from app.services.sample import load_sample  # noqa: E402

SERVER = make_url(
    os.environ.get(
        "CARGOGAP_TEST_DATABASE_URL",
        "postgresql+psycopg://cargogap:cargogap-test@127.0.0.1:15433/cargogap",
    )
)


def main(port: int, mode: str) -> None:
    database = f"cargogap_e2e_{port}"
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        sys.exit("Build the interface first: npm --prefix frontend run build")
    server = create_engine(SERVER, isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {database} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {database}"))
    server.dispose()

    url = SERVER.set(database=database).render_as_string(hide_password=False)
    migrations = Config(str(ROOT / "backend" / "alembic.ini"))
    migrations.attributes["database_url"] = url
    command.upgrade(migrations, "head")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data_dir:
        settings = Settings(
            _env_file=None,
            database_url=url,
            data_dir=Path(data_dir),
            llm_provider=None,
            llm_model=None,
            llm_api_key=None,
            read_only=mode == "read-only",
            auth_mode={"token": AuthMode.TOKEN, "guest": AuthMode.GUEST}.get(mode, AuthMode.LOCAL),
            storage=StorageMode.DATABASE if mode == "guest" else StorageMode.DISK,
            access_tokens="e2e-token=Dana Reviewer@desk",
        )
        app = create_app(settings)
        if mode == "read-only":
            # Nobody can load the sample through a read-only interface, so the operator does.
            with app.state.session_factory() as session:
                load_sample(
                    session,
                    app.state.store,
                    PdfLimits(settings.max_pdf_pages, settings.pdf_timeout_seconds),
                    settings.max_upload_bytes,
                    Actor(settings.reviewer_name, LOCAL_WORKSPACE),
                    settings.fixtures_dir,
                )
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "local")
