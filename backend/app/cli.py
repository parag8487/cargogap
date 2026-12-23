"""Operator commands: ``python -m app.cli seed``."""

from __future__ import annotations

import argparse
import sys

from app.config import get_settings
from app.integrations.pdf import PdfLimits
from app.integrations.storage import open_store
from app.persistence.session import build_engine, build_session_factory
from app.services.actor import LOCAL_WORKSPACE, Actor
from app.services.sample import find_sample, load_sample


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    seed = commands.add_parser("seed", help="create the synthetic sample case if it is missing")
    seed.add_argument("--workspace", default=LOCAL_WORKSPACE)
    options = parser.parse_args(arguments)

    settings = get_settings()
    engine = build_engine(settings.database_url, pool=settings.database_pool)
    actor = Actor(settings.reviewer_name, options.workspace)
    with build_session_factory(engine)() as session:
        case = find_sample(session, actor)
        state = "already present"
        if case is None:
            case = load_sample(
                session,
                open_store(settings, engine),
                PdfLimits(settings.max_pdf_pages, settings.pdf_timeout_seconds),
                settings.max_upload_bytes,
                actor,
                settings.fixtures_dir,
            )
            state = "created"
        sys.stdout.write(f"{case.label}: {state} ({case.id})\n")
    engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
