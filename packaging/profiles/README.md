# TrackHarbor Deployment Profiles

TrackHarbor supports four deployment profiles (§16.3) via YAML configuration
files. Set the `TRACKHARBOR_CONFIG` environment variable to the profile path.

## Profiles

### Development (`development.yaml`)
- Single-process, in-memory rate limiting
- SQLite database (file-backed, local)
- LAN-only connectivity
- Verbose logging, CORS for Vite dev server
- No worker, agent, or relay processes

### Standalone (`standalone.yaml`)
- Single server with automatic tunnel for remote access
- SQLite on persistent volume
- In-memory rate limiting
- Automatic tunnel failover
- Suitable for home server / single-user deployments

### Production (`production.yaml`)
- Multi-process: API server + worker + connectivity agent
- Redis-backed rate limiting
- PostgreSQL (or SQLite for small deployments)
- Automatic tunnel failover with aggressive monitoring
- Separate worker process for background jobs
- Self-hosted relay for P2P signaling
- Suitable for multi-user / high-traffic deployments

### Federation (`federation.yaml`)
- Multi-host federation with replication
- Redis-backed rate limiting
- PostgreSQL for concurrent multi-host access
- Full connectivity stack: LAN + tunnel + P2P + relay
- Automatic replication between federation peers
- High-concurrency worker
- Suitable for distributed / multi-site deployments

## Usage

```bash
# Development
TRACKHARBOR_CONFIG=packaging/profiles/development.yaml uvicorn trackharbor.app:app

# Standalone (Docker)
TRACKHARBOR_CONFIG=packaging/profiles/standalone.yaml \
  docker compose -f packaging/docker/docker-compose.yml up

# Production (Docker with worker + agent)
TRACKHARBOR_CONFIG=packaging/profiles/production.yaml \
  docker compose -f packaging/docker/docker-compose.yml --profile worker --profile agent up

# Federation (Docker with all services)
TRACKHARBOR_CONFIG=packaging/profiles/federation.yaml \
  docker compose -f packaging/docker/docker-compose.yml --profile worker --profile agent --profile relay up
```

## Override

Any setting in the profile can be overridden by environment variables:

```bash
TRACKHARBOR_CONFIG=packaging/profiles/production.yaml \
TRACKHARBOR_LOG_LEVEL=DEBUG \
TRACKHARBOR_DATABASE_URL=sqlite:////data/test.db \
uvicorn trackharbor.app:app
```
