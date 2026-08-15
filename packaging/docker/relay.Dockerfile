# TrackHarbor standalone relay/rendezvous server.
# Build context: repository root (trackharbor/).
#   docker build -f packaging/docker/relay.Dockerfile -t trackharbor-relay .
#   docker run -p 8080:8080 trackharbor-relay

FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        curl \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "uv==0.11.8"

WORKDIR /app

# Copy only the server package (relay needs no ffmpeg/chromaprint).
COPY server/pyproject.toml /app/server/pyproject.toml
COPY server/README.md /app/server/README.md
COPY README.md /app/README.md
COPY server/trackharbor /app/server/trackharbor
COPY server/alembic /app/server/alembic
COPY server/alembic.ini /app/server/alembic.ini
COPY protocols /app/protocols

WORKDIR /app/server
RUN uv pip install --system -e .

ENV TRACKHARBOR_LOG_JSON=true

EXPOSE 8080

# Run the standalone relay server.
CMD ["python", "-m", "trackharbor.relay.server", "--host", "0.0.0.0", "--port", "8080"]
