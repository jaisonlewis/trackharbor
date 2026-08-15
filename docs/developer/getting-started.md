# Getting started — TrackHarbor server (S0 + P0 + S1 + S2 + S3 + S4 + S6 + S7 + P1)

## Prerequisites

- Python 3.11+ (developed against 3.12/3.13)
- [uv](https://github.com/astral-sh/uv) (`pip install uv`) for dependency management
- FFmpeg/ffprobe (for S1 media inspection; included in the Docker image)
- Docker + Docker Compose (for the containerised dev environment)
- Git

## Local development (no Docker)

```bash
cd server
uv sync --extra dev          # install runtime + dev deps
uv run alembic upgrade head  # create/migrate the SQLite database
uv run uvicorn trackharbor.app:app --reload
```

The server listens on <http://127.0.0.1:8000>.

### Useful endpoints

| Endpoint                                            | Purpose                                       |
| --------------------------------------------------- | --------------------------------------------- |
| `GET /`                                             | server root pointers                          |
| `GET /health`                                       | health probe (S0 acceptance)                  |
| `GET /api/docs`                                     | interactive OpenAPI docs                      |
| `GET /api/openapi.json`                             | server's live OpenAPI document                |
| `GET /api/v1/version`                               | TrackHarbor REST API version                  |
| `GET /api/v1/server/capabilities`                   | capability negotiation                        |
| `GET /api/v1/server/identity`                       | stable server identity                        |
| `GET /api/v1/auth`                                  | accepted auth schemes                         |
| `GET /api/v1/jobs/{id}`                             | job status (P0 model; 404 until workers ship) |
| `POST /api/v1/ingest/scan`                          | scan music root (read-only; S1)               |
| `GET /api/v1/ingest/scans/{id}`                     | get scan run status                           |
| `GET /api/v1/ingest/scans/{id}/manifest`            | get full import manifest                      |
| `POST /api/v1/ingest/scans/{id}/commit`             | commit proposed moves (dry-run or real)       |
| `POST /api/v1/ingest/recover`                       | check interrupted commit status               |
| `POST /api/v1/ingest/rollback`                      | roll back the last commit                     |
| `POST /api/v1/metadata/match`                       | match audio file to metadata sources (S2)     |
| `GET /api/v1/metadata/reviews`                      | list pending metadata reviews                 |
| `POST /api/v1/metadata/reviews/{id}/approve`        | approve a review candidate                    |
| `POST /api/v1/metadata/reviews/{id}/reject`         | reject a review, keep original tags           |
| `POST /api/v1/metadata/rollback/{snapshot_id}`      | roll back a metadata correction               |
| `GET /api/v1/artwork/discover/{audio_file_id}`      | discover local artwork (S3)                   |
| `POST /api/v1/artwork/fetch/{album_id}`             | fetch artwork from Cover Art Archive          |
| `GET /api/v1/artwork/artist/{id}/md`                | get ARTIST.md content                         |
| `POST /api/v1/artwork/artist/{id}/md`               | write ARTIST.md                               |
| `GET /api/v1/artwork/album/{id}/md`                 | get ALBUM.md content                          |
| `POST /api/v1/artwork/album/{id}/md`                | write ALBUM.md                                |
| `GET /api/v1/lyrics/{audio_file_id}`                | get lyrics (trackharbor.lyrics/1) (S4)        |
| `POST /api/v1/lyrics/{audio_file_id}`               | write lyrics sidecar                          |
| `POST /api/v1/lyrics/{audio_file_id}/fetch`         | fetch lyrics from LRCLIB                      |
| `GET /api/v1/lyrics/{audio_file_id}/lrc`            | get LRC format text                           |
| `GET /api/v1/stream/{audio_file_id}`                | stream audio (original or transcoded) (S6)    |
| `GET /api/v1/stream/{audio_file_id}/info`           | get stream info                               |
| `GET /api/v1/stream/profiles`                       | list transcode profiles                       |
| `POST /api/v1/users/pairing/code`                   | generate a pairing code (S7)                  |
| `POST /api/v1/users/pairing/pair`                   | pair a device with a code                     |
| `GET /api/v1/users/devices`                         | list paired devices                           |
| `POST /api/v1/users/devices/{id}/revoke`            | revoke a device                               |
| `GET /api/v1/users`                                 | list users                                    |
| `GET /api/v1/library/artists`                       | list artists (paginated) (P1)                 |
| `GET /api/v1/library/artists/{id}`                  | artist detail                                 |
| `GET /api/v1/library/artists/{id}/albums`           | albums by artist                              |
| `GET /api/v1/library/albums`                        | list albums (paginated)                       |
| `GET /api/v1/library/albums/{id}`                   | album detail                                  |
| `GET /api/v1/library/albums/{id}/tracks`            | tracks in album                               |
| `GET /api/v1/library/tracks`                        | list tracks (paginated)                       |
| `GET /api/v1/library/tracks/{id}`                   | track detail with stream path                 |
| `GET /api/v1/library/search?q=`                     | search artists/albums/tracks                  |
| `GET /api/v1/library/playlists`                     | list playlists                                |
| `POST /api/v1/library/playlists`                    | create playlist                               |
| `GET /api/v1/library/playlists/{id}`                | playlist detail with tracks                   |
| `DELETE /api/v1/library/playlists/{id}`             | delete playlist                               |
| `POST /api/v1/library/playlists/{id}/tracks`        | add track to playlist                         |
| `DELETE /api/v1/library/playlists/{id}/tracks/{tid}`| remove track from playlist                    |
| `GET /api/v1/library/favourites`                    | list favourite tracks                         |
| `POST /api/v1/library/favourites/{track_id}`        | favourite a track                             |
| `DELETE /api/v1/library/favourites/{track_id}`      | unfavourite a track                           |
| `GET /api/v1/library/history`                       | get play history                              |
| `POST /api/v1/library/history`                      | record a play event                           |

## Checks

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy trackharbor
uv run pytest -ra
```

## Docker

```bash
# from the repository root
docker compose -f packaging/docker/docker-compose.yml up --build
curl -s http://localhost:8000/health
```

## Configuration

Settings load from (increasing priority):

1. built-in defaults (`trackharbor/config.py`)
2. a YAML file at `TRACKHARBOR_CONFIG`
3. environment variables prefixed `TRACKHARBOR_`

Common variables:

| Variable                  | Default                          | Notes                                          |
| ------------------------- | -------------------------------- | ---------------------------------------------- |
| `TRACKHARBOR_ENVIRONMENT` | `development`                    |                                                |
| `TRACKHARBOR_HOST`        | `127.0.0.1`                      |                                                |
| `TRACKHARBOR_PORT`        | `8000`                           |                                                |
| `TRACKHARBOR_DATABASE_URL`| `sqlite:///./data/trackharbor.db`|                                                |
| `TRACKHARBOR_LOG_LEVEL`   | `INFO`                           |                                                |
| `TRACKHARBOR_LOG_JSON`    | `false`                          | `true` in production                           |
| `TRACKHARBOR_MUSIC_ROOT`  | (unset)                          | canonical library root; never written on boot  |

## What is NOT in S0/P0/S1/S2/S3/S4/S6/S7/P1

P1 adds the library browsing API (artists, albums, tracks, search),
playlists, favourites, and play history. The following are still NOT
implemented:

- CD ripping (S5)
- Remote connectivity (S8)
- Duplicate detection / integrity (S9)
- Music intelligence / radio (S10, S11)
- Federation (S12)
- Web reference client (W0-W3)
