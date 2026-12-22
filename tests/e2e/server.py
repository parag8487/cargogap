"""Start the real application on an empty database for browser tests.

The built interface, the API, Postgres and the PDF worker are all the shipped ones.
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import uvicorn  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import create_engine, make_url, text  # noqa: E402

from alembic import command  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

DATABASE = "cargogap_e2e"
SERVER = make_url(
    os.environ.get(
        "CARGOGAP_TEST_DATABASE_URL",
        "postgresql+psycopg://cargogap:cargogap-test@127.0.0.1:55433/cargogap",
    )
)


def main() -> None:
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        sys.exit("Build the interface first: npm --prefix frontend run build")
    server = create_engine(SERVER, isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {DATABASE}"))
    server.dispose()

    url = SERVER.set(database=DATABASE).render_as_string(hide_password=False)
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
        )
        uvicorn.run(
            create_app(settings),
            host="127.0.0.1",
            port=int(os.environ.get("CARGOGAP_E2E_PORT", "8011")),
            log_level="warning",
        )


if __name__ == "__main__":
    main()
