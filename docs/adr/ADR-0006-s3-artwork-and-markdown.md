# ADR-0006: S3 artwork and Markdown enrichment

- **Status:** Accepted
- **Date:** 2026-08-13
- **Phase:** S3

## Context

Plan section S3 requires artwork discovery, Cover Art Archive
integration, local artwork preservation, and Markdown sidecar generation
(ARTIST.md, ALBUM.md). The canonical layout includes these sidecars.

## Decisions

### Local artwork discovery

- Recognised filenames: cover, folder, album, albumart, front, back,
  albumartsmall, cover_front, cover_back.
- Recognised extensions: jpg, jpeg, png, webp, bmp, tiff, gif.
- Discovery is read-only: it only lists files, never modifies them.
- Local artwork is preserved during commit (not overwritten by
  downloaded artwork without explicit user approval).

### Cover Art Archive

- Direct HTTP calls to `coverartarchive.org` (no language wrapper).
- Requires a MusicBrainz release ID to look up artwork.
- 404 returns an empty list (graceful degradation).
- Timeouts and error handling per ADR-0003.

### Markdown sidecars

- `ARTIST.md`: artist name, MusicBrainz ID, biography, extra metadata.
- `ALBUM.md`: album title, artist, year, MusicBrainz ID, description.
- Both are human-readable Markdown files in the canonical library layout.
- Read/write via API endpoints.

## Consequences

- Artwork discovery is safe and read-only.
- Cover Art Archive is optional (graceful degradation on 404/timeout).
- Markdown sidecars are human-editable and machine-readable.
- Local artwork is never overwritten without explicit approval.
