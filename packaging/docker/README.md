# TrackHarbor Docker packaging

## Development

```bash
# from the repository root (trackharbor/)
docker compose -f packaging/docker/docker-compose.yml up --build
```

The server starts on <http://localhost:8000>. On first boot it runs
`alembic upgrade head` against a fresh SQLite database in the
`trackharbor-data` volume, then launches uvicorn.

S0 acceptance checks:

```bash
curl -s http://localhost:8000/health | jq .
curl -s http://localhost:8000/api/v1/version | jq .
curl -s http://localhost:8000/api/v1/server/capabilities | jq .
```

`/health` should report `"status": "healthy"` and `"database": "ok"`.

## Notes

- The image is a development image (S0+S1). A smaller production image and
  multi-stage build arrive once the dependency surface stabilises.
- `ffmpeg`/`ffprobe` are included for S1 media inspection and S6 transcoding.

## OpenSubsonic / Navidrome

TrackHarbor implements the OpenSubsonic API **natively** at `/rest/*.view`.
This means Subsonic/OpenSubsonic-compatible clients (DSub, Ultrasonic,
Symphonium, Tempo, etc.) can connect directly to TrackHarbor without a
separate Navidrome container.

For users who prefer Navidrome's web UI or its specific streaming features,
an optional `navidrome` service is included in the compose file. Enable it
with the `navidrome` profile:

```bash
docker compose -f packaging/docker/docker-compose.yml --profile navidrome up
```

Navidrome will be available at <http://localhost:4533> and will read from
the same music library volume (read-only). TrackHarbor remains the
canonical library manager; Navidrome acts purely as a streaming front-end.

## Security

- Rate limiting (300 req/min default, 10 req/min for auth endpoints) is
  enabled by default. Adjust via environment variables in production.
- Audit logs are emitted via structlog with `audit.*` event keys.
- Passwords are hashed with bcrypt (cost factor 12).
- Device tokens are hashed with SHA-256 (lookup hash, not a password hash).
