# ADR-0010: P1 playback/library API

- **Status:** Accepted
- **Date:** 2026-08-13
- **Phase:** P1

## Context

Plan section P1 requires a read-only library browsing API for clients,
plus playlists, favourites, and play history. This is the primary API
that web and native clients use to browse and play music.

## Decisions

### Library browsing endpoints

- `GET /api/v1/library/artists` — paginated artist list
- `GET /api/v1/library/artists/{id}` — artist detail with counts
- `GET /api/v1/library/artists/{id}/albums` — albums by artist
- `GET /api/v1/library/albums` — paginated album list
- `GET /api/v1/library/albums/{id}` — album detail
- `GET /api/v1/library/albums/{id}/tracks` — tracks in album
- `GET /api/v1/library/tracks` — paginated track list
- `GET /api/v1/library/tracks/{id}` — track detail with stream path
- `GET /api/v1/library/search?q=` — search artists/albums/tracks

All list endpoints support `limit` and `offset` pagination.

### Playlists

- `GET /api/v1/library/playlists` — list playlists
- `POST /api/v1/library/playlists` — create playlist
- `GET /api/v1/library/playlists/{id}` — playlist detail with tracks
- `DELETE /api/v1/library/playlists/{id}` — delete playlist
- `POST /api/v1/library/playlists/{id}/tracks` — add track
- `DELETE /api/v1/library/playlists/{id}/tracks/{track_id}` — remove track

Playlists support position-ordered tracks. The `PlaylistTrack` join
table maintains ordering via a `position` column.

### Favourites

- `GET /api/v1/library/favourites` — list favourite tracks
- `POST /api/v1/library/favourites/{track_id}` — favourite a track
- `DELETE /api/v1/library/favourites/{track_id}` — unfavourite

Favourites are unique per (user, track) pair via a unique index.

### Play history

- `GET /api/v1/library/history` — get play history
- `POST /api/v1/library/history` — record a play event

History is ordered by `played_at` descending. Each entry records the
track, user (optional), and timestamp.

### Track detail includes stream path

The track detail response includes `stream_path` which points to the
S6 streaming endpoint (`/api/v1/stream/{audio_file_id}`). Clients use
this to play the track.

## Consequences

- Clients have a complete browsing API for the library.
- Playlists, favourites, and history provide personalisation.
- The API is read-only for browsing; mutations are explicit.
- Pagination prevents large response payloads.
- Search is case-insensitive across artists, albums, and tracks.
