#!/bin/sh
# Bring the schema up to date, then serve. A read-only instance cannot load the sample itself.
set -eu

alembic upgrade head
if [ "${CARGOGAP_READ_ONLY:-false}" = "true" ]; then
    python -m app.cli seed
fi
exec uvicorn --factory app.main:create_app --host 0.0.0.0 --port 8000 --no-access-log
