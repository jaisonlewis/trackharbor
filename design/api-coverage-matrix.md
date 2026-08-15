# API Coverage Matrix

Maps every server API endpoint to its UI representation.

**Legend:**
- ✅ Fully covered in UI
- ⚠️ Partially covered (internal use only, or limited UI)
- ❌ Not covered in UI

---

## Health & Meta (5 endpoints)

| Endpoint | Method | UI Location | Status |
|----------|--------|-------------|--------|
| `/health` | GET | AdminPage > Health tab | ✅ |
| `/api/v1/version` | GET | AdminPage > Health tab (implicit) | ⚠️ |
| `/server/capabilities` | GET | LoginPage + AdminPage > Health | ✅ |
| `/server/identity` | GET | LoginPage | ✅ |
| `/auth` | GET | LoginPage (implicit in pairing flow) | ⚠️ |

## Ingest / Scan (7 endpoints)

| Endpoint | Method | UI Location | Status |
|----------|--------|-------------|--------|
| `/ingest/scan` | POST | AdminPage > Scan tab | ✅ |
| `/ingest/scans/{id}` | GET | AdminPage > Scan tab | ✅ |
| `/ingest/scans/{id}/manifest` | GET | AdminPage > Scan tab | ✅ |
| `/ingest/scans/{id}/commit` | POST | AdminPage > Scan tab | ✅ |
| `/ingest/scans/{id}/recover` | POST | AdminPage > Scan tab | ✅ |
| `/ingest/scans/{id}/rollback` | POST | AdminPage > Scan tab | ✅ |
| `/ingest/rebuild` | POST | AdminPage > Scan tab | ✅ |

## Library (20 endpoints)

| Endpoint | Method | UI Location | Status |
|----------|--------|-------------|--------|
| `/library/artists` | GET | ArtistsPage | ✅ |
| `/library/artists/{id}` | GET | ArtistDetailPage | ✅ |
| `/library/artists/{id}/albums` | GET | ArtistDetailPage | ✅ |
| `/library/albums` | GET | AlbumsPage | ✅ |
| `/library/albums/{id}` | GET | AlbumDetailPage | ✅ |
| `/library/albums/{id}/tracks` | GET | AlbumDetailPage | ✅ |
| `/library/tracks` | GET | TracksPage | ✅ |
| `/library/tracks/{id}` | GET | TrackList (internal) | ✅ |
| `/library/search` | GET | SearchPage | ✅ |
| `/library/playlists` | GET | PlaylistsPage | ✅ |
| `/library/playlists` | POST | PlaylistsPage | ✅ |
| `/library/playlists/{id}` | GET | PlaylistsPage | ✅ |
| `/library/playlists/{id}` | DELETE | PlaylistsPage | ✅ |
| `/library/playlists/{id}/tracks` | POST | PlaylistsPage | ✅ |
| `/library/playlists/{id}/tracks/{tid}` | DELETE | PlaylistsPage | ✅ |
| `/library/favourites` | GET | FavouritesPage | ✅ |
| `/library/favourites/{id}` | POST | FavouritesPage | ✅ |
| `/library/favourites/{id}` | DELETE | FavouritesPage | ✅ |
| `/library/history` | GET | HistoryPage | ✅ |
| `/library/history` | POST | PlayerContext (internal) | ✅ |

## Streaming (3 endpoints)

| Endpoint | Method | UI Location | Status |
|----------|--------|-------------|--------|
| `/streaming/profiles` | GET | SettingsPage (quality selector) | ✅ |
| `/streaming/{id}/info` | GET | PlayerContext (internal) | ✅ |
| `/streaming/{id}` | GET | PlayerContext (audio element) | ✅ |

## Artwork (6 endpoints)

| Endpoint | Method | UI Location | Status |
|----------|--------|-------------|--------|
| `/artwork/discover/{audio_file_id}` | GET | ArtworkReviewPage | ✅ |
| `/artwork/fetch/{album_id}` | POST | ArtworkReviewPage | ✅ |
| `/artwork/artist/{id}/md` | GET | ArtworkReviewPage | ✅ |
| `/artwork/artist/{id}/md` | POST | ArtworkReviewPage | ✅ |
| `/artwork/album/{id}/md` | GET | ArtworkReviewPage | ✅ |
| `/artwork/album/{id}/md` | POST | ArtworkReviewPage | ✅ |

## Metadata (5 endpoints)

| Endpoint | Method | UI Location | Status |
|----------|--------|-------------|--------|
| `/metadata/match` | POST | MetadataReviewPage | ✅ |
| `/metadata/reviews` | GET | MetadataReviewPage | ✅ |
| `/metadata/reviews/{id}/approve` | POST | MetadataReviewPage | ✅ |
| `/metadata/reviews/{id}/reject` | POST | MetadataReviewPage | ✅ |
| `/metadata/rollback/{snapshot_id}` | POST | MetadataReviewPage | ✅ |

## Lyrics (4 endpoints)

| Endpoint | Method | UI Location | Status |
|----------|--------|-------------|--------|
| `/lyrics/{audio_file_id}` | GET | LyricsView + LyricsReviewPage | ✅ |
| `/lyrics/{audio_file_id}` | POST | LyricsView + LyricsReviewPage | ✅ |
| `/lyrics/{audio_file_id}/fetch` | POST | LyricsView + LyricsReviewPage | ✅ |
| `/lyrics/{audio_file_id}/lrc` | GET | LyricsReviewPage (export) | ✅ |

## Users & Pairing (5 endpoints)

| Endpoint | Method | UI Location | Status |
|----------|--------|-------------|--------|
| `/users/pairing/code` | POST | AdminPage > Users tab | ✅ |
| `/users/pairing/pair` | POST | LoginPage | ✅ |
| `/users/devices` | GET | AdminPage > Users tab | ✅ |
| `/users/devices/{id}/revoke` | POST | AdminPage > Users tab | ✅ |
| `/users` | GET | AdminPage > Users tab | ✅ |

## Jobs (1 endpoint)

| Endpoint | Method | UI Location | Status |
|----------|--------|-------------|--------|
| `/jobs/{job_id}` | GET | AdminPage > Scan tab (job status) | ✅ |

## Connectivity (4 endpoints)

| Endpoint | Method | UI Location | Status |
|----------|--------|-------------|--------|
| `/connectivity/status` | GET | AdminPage > Connectivity tab | ✅ |
| `/connectivity/enable` | POST | AdminPage > Connectivity tab | ✅ |
| `/connectivity/disable` | POST | AdminPage > Connectivity tab | ✅ |
| `/connectivity/route-hints` | GET | AdminPage > Connectivity tab | ✅ |

## Integrity (5 endpoints)

| Endpoint | Method | UI Location | Status |
|----------|--------|-------------|--------|
| `/integrity/duplicates` | GET | AdminPage > Duplicates tab | ✅ |
| `/integrity/duplicates/{id}/quarantine` | POST | AdminPage > Duplicates tab | ✅ |
| `/integrity/scan` | POST | AdminPage > Integrity tab | ✅ |
| `/integrity/report` | GET | AdminPage > Integrity tab | ✅ |
| `/integrity/backup` | POST | AdminPage > Integrity tab | ✅ |

## Ripping (7 endpoints)

| Endpoint | Method | UI Location | Status |
|----------|--------|-------------|--------|
| `/ripping/drives` | GET | AdminPage > Ripping tab | ✅ |
| `/ripping/scan` | POST | AdminPage > Ripping tab | ✅ |
| `/ripping/rip` | POST | AdminPage > Ripping tab | ✅ |
| `/ripping/jobs` | GET | AdminPage > Ripping tab | ✅ |
| `/ripping/jobs/{id}` | GET | AdminPage > Ripping tab | ✅ |
| `/ripping/jobs/{id}/pause` | POST | AdminPage > Ripping tab | ✅ |
| `/ripping/jobs/{id}/retry` | POST | AdminPage > Ripping tab | ✅ |

## Analysis (3 endpoints)

| Endpoint | Method | UI Location | Status |
|----------|--------|-------------|--------|
| `/analysis/analyze/{audio_file_id}` | POST | AnalysisPage | ✅ |
| `/analysis/{track_id}` | GET | AnalysisPage | ✅ |
| `/analysis/{track_id}/override` | POST | AnalysisPage | ✅ |

## Radio (4 endpoints)

| Endpoint | Method | UI Location | Status |
|----------|--------|-------------|--------|
| `/radio/play` | POST | RadioPage | ✅ |
| `/radio/feedback` | POST | RadioPage | ✅ |
| `/radio/session/{id}` | GET | RadioPage | ✅ |
| `/radio/session/{id}/next` | POST | RadioPage | ✅ |

## Federation (6 endpoints)

| Endpoint | Method | UI Location | Status |
|----------|--------|-------------|--------|
| `/federation/hosts` | GET | FederationPage | ✅ |
| `/federation/hosts` | POST | FederationPage | ✅ |
| `/federation/hosts/{id}` | GET | FederationPage | ✅ |
| `/federation/hosts/{id}` | DELETE | FederationPage | ✅ |
| `/federation/logical/{mb_recording_id}` | GET | FederationPage | ✅ |
| `/federation/search` | GET | FederationPage | ✅ |

---

## Summary

| Category | Total | Covered | Partial | Not Covered |
|----------|-------|---------|---------|-------------|
| Health & Meta | 5 | 3 | 2 | 0 |
| Ingest | 7 | 7 | 0 | 0 |
| Library | 20 | 20 | 0 | 0 |
| Streaming | 3 | 3 | 0 | 0 |
| Artwork | 6 | 6 | 0 | 0 |
| Metadata | 5 | 5 | 0 | 0 |
| Lyrics | 4 | 4 | 0 | 0 |
| Users | 5 | 5 | 0 | 0 |
| Jobs | 1 | 1 | 0 | 0 |
| Connectivity | 4 | 4 | 0 | 0 |
| Integrity | 5 | 5 | 0 | 0 |
| Ripping | 7 | 7 | 0 | 0 |
| Analysis | 3 | 3 | 0 | 0 |
| Radio | 4 | 4 | 0 | 0 |
| Federation | 6 | 6 | 0 | 0 |
| **Total** | **85** | **83** | **2** | **0** |

The 2 "partial" entries are:
- `/api/v1/version` — version info is shown implicitly in health but not as a dedicated display
- `/auth` — auth model is used implicitly in the login flow but not displayed as a separate page

Both are informational endpoints that don't require dedicated UI surfaces.
