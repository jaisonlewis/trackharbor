# TrackHarbor server architecture (S0 + P0 + S1 + S2 + S3 + S4 + S6 + S7 + P1)

## Layers

```text
trackharbor/
├── app.py          FastAPI app factory, lifespan, engine management
├── config.py       Settings (defaults < YAML < env)
├── logging.py      structlog configuration
├── api/            HTTP layer: routers, error envelope handlers
│   ├── health.py       GET /health
│   ├── version.py      GET /api/v1/version
│   ├── capabilities.py GET /api/v1/server/capabilities, /api/v1/server/identity, /api/v1/auth
│   ├── jobs.py         GET /api/v1/jobs/{id}
│   ├── ingest.py       POST /api/v1/ingest/scan, GET /scans/{id}, POST /scans/{id}/commit
│   ├── metadata.py     POST /api/v1/metadata/match, GET /reviews, POST /reviews/{id}/approve
│   ├── artwork.py      GET/POST artwork discover, fetch, ARTIST.md, ALBUM.md
│   ├── lyrics.py       GET/POST lyrics, fetch from LRCLIB, LRC format
│   ├── streaming.py    GET /stream/{id}, profiles, stream info
│   ├── users.py        POST pairing/code, pairing/pair, devices, revoke
│   ├── library.py      GET artists/albums/tracks, search, playlists, favourites, history
│   └── errors.py       standard ErrorEnvelope handlers
├── domain/         Pure protocol/response models (no I/O)
│   └── schemas.py      Pydantic models mirroring the OpenAPI document
├── ingest/         S1: filesystem scanner and canonical library
│   ├── ffprobe.py      ffprobe media inspection (subprocess, read-only)
│   ├── hashing.py      SHA-256 file hashing (streamed)
│   ├── scanner.py      read-only directory walker + audio discovery
│   ├── canonical.py    canonical path generator (Artist/YYYY - Album/NN - Track.ext)
│   ├── manifest.py     import manifest builder (scan -> proposed moves)
│   └── commit.py       dry-run + journaled reversible commit + rollback
├── metadata/       S2: metadata identification and correction
│   ├── fingerprint.py  Chromaprint/fpcalc wrapper (graceful degradation)
│   ├── acoustid.py     direct AcoustID REST client (no pyacoustid)
│   ├── musicbrainz.py  MusicBrainz REST client
│   ├── matcher.py      candidate matching + confidence scoring
│   ├── correction.py   proposed correction + commit/rollback + provenance
│   └── review.py       review queue model
├── artwork/        S3: artwork discovery and Markdown enrichment
│   ├── coverart.py     Cover Art Archive REST client
│   ├── local.py        local artwork discovery and preservation
│   └── markdown.py     ARTIST.md / ALBUM.md sidecar generation
├── lyrics/         S4: lyrics sidecars and LRCLIB integration
│   ├── schema.py       trackharbor.lyrics/1 JSON schema
│   ├── lrclib.py       LRCLIB REST client + LRC parsing
│   └── sidecar.py      .lyrics.json and .lrc file I/O
├── streaming/      S6: audio streaming and transcoding
│   ├── backend.py      StreamingBackend abstract interface
│   ├── profiles.py     transcode profiles (opus_128, opus_64, mp3_192)
│   ├── transcoder.py   FFmpeg transcoding + cache in derived_data_root
│   └── local.py        LocalStreamingBackend (original + transcoded)
├── users/          S7: users, devices, and pairing
│   └── pairing.py      code generation, device pairing, revocation
└── db/             SQLAlchemy + Alembic
    ├── base.py        declarative base + naming convention
    ├── models.py      S0: schema_version, server_identity, settings, users,
    │                  devices, jobs
    │                  S1: artists, albums, tracks, audio_files, scan_runs,
    │                  import_manifests
    │                  S2: tag_snapshots, metadata_candidates, metadata_reviews
    └── session.py     engine factory + session context manager
```

## Key invariants (plan section 0.1)

1. **Filesystem is authoritative.** The DB is an index/state store. The
   scanner is read-only; only the explicit commit operation moves files.
2. **No destructive changes without explicit commit.** Scanning never
   modifies files. Commit requires `dry_run=false` and is journaled for
   rollback.
3. **Open protocols first.** `ServerCapabilities.open_subsonic` advertises
   OpenSubsonic compatibility (false in P0; enabled when streaming ships).
4. **AI is optional.** No LLM dependency in S0/P0/S1.
5. **Versioned API.** `/api/v1/version` returns `major.minor.patch`; breaking
   changes require a `major` bump (ADR-0001).

## S1 canonical library layout

```text
Music/
└── Artist/
    ├── ARTIST.md
    └── YYYY - Album/
        ├── ALBUM.md
        ├── metadata.json
        ├── cover.jpg
        ├── 01 - Track.flac
        ├── 01 - Track.lyrics.json
        └── 01 - Track.lrc
```

- `metadata.json` (schema `trackharbor.album_metadata/1`) is written per
  album during commit, enabling database rebuild from sidecars.
- `ARTIST.md`, `ALBUM.md`, `cover.jpg`, `*.lyrics.json`, `*.lrc` are
  populated by later phases (S3, S4).

## Engine lifecycle

`get_app_engine()` lazily builds a process-wide engine from settings and
caches it on a module global. The FastAPI lifespan disposes it on shutdown.
Tests call `reset_app_engine()` + `reset_settings()` between cases.

For first-boot convenience (`docker compose up` with no manual migrate),
the lifespan also calls `Base.metadata.create_all(engine)` after starting.
Alembic remains the canonical migration path; `create_all` only seeds a
fresh DB and is a no-op once tables exist.

## Error handling

All errors return the standard `ErrorEnvelope` (see
`protocols/trackharbor-openapi.yaml`). Handlers are registered for:

- `TrackHarborError` (domain errors with stable `code`s)
- `StarletteHTTPException` (mapped to `trackharbor.http_{status}`)
- `RequestValidationError` (FastAPI request validation)

`X-Request-Id` is echoed in the envelope when supplied.
