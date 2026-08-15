# TrackHarbor connectivity agent.
# Monitors tunnel health and handles failover.
# Build context: repository root (trackharbor/).
#   docker build -f packaging/docker/connectivity-agent.Dockerfile -t trackharbor-agent .
#   docker run -v trackharbor-data:/data trackharbor-agent
#
# Cloudflare tunnel support (cloudflared) is OPTIONAL.
# To enable Cloudflare tunnels, install cloudflared at runtime:
#   docker run -e TRACKHARBOR_CONNECTIVITY_TUNNEL_ENABLED=true \
#     -v /usr/bin/cloudflared:/usr/local/bin/cloudflared:ro \
#     trackharbor-agent
# Or build a derived image that adds cloudflared.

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
    TRACKHARBOR_LOG_JSON=true

VOLUME ["/data"]

EXPOSE 8001

# Run the connectivity agent.
# Cloudflare tunnel support is optional — the agent gracefully degrades
# when cloudflared is not installed and logs a warning instead of failing.
CMD ["python", "-m", "trackharbor.connectivity.agent", "--status-port", "8001"]
