#!/bin/sh
# Bring the schema up to date, then serve. A read-only instance cannot load the sample itself.
set -eu

# A database that sleeps when idle can refuse the first connections while it wakes.
attempt=1
until alembic upgrade head; do
    [ "$attempt" -lt 10 ] || exit 1
    attempt=$((attempt + 1))
    sleep 3
done
if [ "${CARGOGAP_READ_ONLY:-false}" = "true" ]; then
    python -m app.cli seed
fi
exec uvicorn --factory app.main:create_app --host 0.0.0.0 --port "${PORT:-8000}" --no-access-log
