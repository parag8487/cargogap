# syntax=docker/dockerfile:1

FROM node:22-slim AS interface
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    PATH=/srv/cargogap/backend/.venv/bin:$PATH
RUN pip install --no-cache-dir uv==0.12.3 \
    && useradd --system --uid 10001 --create-home cargogap \
    && install -d -o cargogap /data
WORKDIR /srv/cargogap/backend
COPY backend/pyproject.toml backend/uv.lock ./
# The base image ships without compiled modules, and the app may not write them. Without this step
# every start, and every PDF worker, compiles all the libraries again.
RUN uv sync --locked --no-dev --no-cache \
    && python -m compileall -q -j 0 --invalidation-mode unchecked-hash /usr/local/lib/python3.13 .venv
COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY backend/app ./app
COPY backend/docker-entrypoint.sh ./
RUN python -m compileall -q --invalidation-mode unchecked-hash app alembic
COPY fixtures/golden /srv/cargogap/fixtures/golden
COPY --from=interface /build/dist /srv/cargogap/frontend/dist
USER cargogap
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=40s --retries=5 \
    CMD ["python", "-c", "import os, urllib.request as r; r.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", 8000)}/api/health', timeout=2)"]
ENTRYPOINT ["sh", "./docker-entrypoint.sh"]
