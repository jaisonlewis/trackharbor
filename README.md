# TrackHarbor

Self-hosted music library server, web player, and native clients.

The filesystem is authoritative for the music collection. The database is an
index and application state store. See
[`../01_SERVER_PLAN.md`](../01_SERVER_PLAN.md) for the full implementation
plan and non-negotiable product rules.

## Repository layout

```text
trackharbor/
├── server/      Python FastAPI server (S0..S13)
├── protocols/   OpenAPI + JSON schemas (P0..P4)
├── web/         React PWA reference client (W0-W3)
├── android/     Kotlin / Jetpack Compose (later)
├── ios/         Swift / SwiftUI (later)
├── macos/       Swift / SwiftUI (later)
├── windows/     C# / WinUI 3 (later)
├── linux/       Rust / GTK 4 (later)
├── test-vectors/  shared conformance fixtures
├── docs/        architecture, ADRs, API docs
├── packaging/   docker, native packages
└── .github/     CI workflows
```

## Current status

**Implemented:**

- S0: Server bootstrap, config, logging, DB, migrations, health, version
- P0: Protocol skeleton, OpenAPI, JSON Schema, CI, Docker
- S1: Filesystem scanner, canonical paths, reversible commit/rollback
- S2: Metadata matching (fingerprint, AcoustID, MusicBrainz, review queue)
- S3: Artwork discovery, Cover Art Archive, ARTIST.md/ALBUM.md sidecars
- S4: Lyrics (trackharbor.lyrics/1 schema, LRCLIB, LRC compatibility)
- S6: Streaming and transcoding (FFmpeg, Opus/MP3 profiles, derived cache)
- S7: Users, device pairing (QR codes), revocation
- P1: Library browsing API (artists, albums, tracks, search, playlists, favourites, history)
- W0-W3: Web reference client (React PWA, library browser, player, lyrics)

**Not yet implemented:**

- S5: CD ripping
- S8: Remote connectivity
- S9: Duplicate detection / integrity
- S10-S11: Music intelligence / radio
- S12: Federation
- Native clients (Android, iOS, macOS, Windows, Linux)

## Quick start (development)

```bash
cd server
uv sync
uv run alembic upgrade head
uv run uvicorn trackharbor.app:app --reload
```

Or with Docker:

```bash
docker compose -f packaging/docker/docker-compose.yml up
```

See [`docs/developer/getting-started.md`](docs/developer/getting-started.md).
