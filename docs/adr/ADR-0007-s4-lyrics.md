# ADR-0007: S4 lyrics schema and LRCLIB integration

- **Status:** Accepted
- **Date:** 2026-08-13
- **Phase:** S4

## Context

Plan section S4 requires lyrics support. The canonical format must be
TrackHarbor-owned (not Lyricsfile, per ADR-0003). LRC compatibility is
required for external players. LRCLIB is the primary source for synced
lyrics.

## Decisions

### Canonical format: `trackharbor.lyrics/1`

A TrackHarbor-owned JSON schema stored as `*.lyrics.json` sidecars:

```json
{
  "schema": "trackharbor.lyrics/1",
  "title": "Decades",
  "artist": "Joy Division",
  "duration_seconds": 350.5,
  "synced": true,
  "lines": [
    {"time": 12.5, "text": "First line"},
    {"time": 16.0, "text": "Second line"}
  ],
  "source": "lrclib",
  "provenance": {"lrclib_id": 12345}
}
```

- Supports both synced (with timestamps) and plain (no timestamps) lyrics.
- `source` and `provenance` fields track where lyrics came from.
- This is NOT Lyricsfile (ADR-0003).

### LRC compatibility

- `*.lrc` files are written alongside `*.lyrics.json` for synced lyrics.
- LRC parsing handles multiple timestamps per line and metadata tags.
- LRC is a compatibility format, not the canonical source.

### LRCLIB integration

- Direct HTTP calls to `lrclib.net/api` (no language wrapper).
- Search by artist, title, album, and duration.
- Prefers synced lyrics over plain.
- Graceful degradation: returns None if no match found.
- Timeouts and error handling per ADR-0003.

### Lyricsfile import/export

- Lyricsfile is NOT the canonical format (ADR-0003).
- Import/export may be added later as a conversion feature.

## Consequences

- Lyrics are stored in a self-describing JSON format with provenance.
- LRC files provide compatibility with external players.
- LRCLIB is optional (graceful degradation).
- The canonical format is extensible (new fields can be added without
  breaking existing sidecars).
