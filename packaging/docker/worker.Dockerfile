# TrackHarbor background worker.
# Build context: repository root (trackharbor/).
#   docker build -f packaging/docker/worker.Dockerfile -t trackharbor-worker .
#   docker run -v trackharbor-data:/data trackharbor-worker

FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        curl \
        ffmpeg \
        libchromaprint-tools \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "uv==0.11.8"

WORKDIR /app

COPY server/pyproject.toml /app/server/pyproject.toml
COPY server/README.md /app/server/README.md
COPY README.md /app/README.md
COPY server/trackharbor /app/server/trackharbor
COPY server/alembic /app/server/alembic
COPY server/alembic.ini /app/server/alembic.ini
COPY protocols /app/protocols

WORKDIR /app/server
RUN uv pip install --system -e .

ENV TRACKHARBOR_DATABASE_URL=sqlite:////data/trackharbor.db \
    TRACKHARBOR_DERIVED_DATA_ROOT=/data/derived \
    TRACKHARBOR_LOG_JSON=true

VOLUME ["/data"]

# Run the worker process.
CMD ["python", "-m", "trackharbor.worker"]
