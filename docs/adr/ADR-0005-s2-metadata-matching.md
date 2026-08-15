# ADR-0005: S2 metadata matching hierarchy and review queue

- **Status:** Accepted
- **Date:** 2026-08-13
- **Phase:** S2

## Context

Plan section S2 requires metadata identification using MusicBrainz,
Chromaprint/AcoustID, and existing tags. Matching must be deterministic
before optional AI. Ambiguous matches require user review. Original tags
must remain recoverable (plan rule 0.1.2). AI cannot overwrite a
high-confidence deterministic match (plan rule 0.1.9).

## Decisions

### Matching hierarchy

Candidates are produced in priority order:

1. **Fingerprint** (Chromaprint via `fpcalc` → AcoustID REST → MusicBrainz
   recording ID). Highest confidence. Gracefully degrades to None if
   `fpcalc` is not installed.
2. **MusicBrainz search** (by existing tags: artist + title + release).
   Confidence from MusicBrainz search score (0-100 → 0.0-1.0).
3. **Existing tags** (from ffprobe). Fixed confidence 0.60 — tags may be
   wrong but are a valid source.
4. **Filename/folder parse** (artist/album from folder, track/title from
   filename). Fixed confidence 0.40.
5. **AI** (future). Capped at 0.49 confidence — can never auto-apply.

### Confidence thresholds

- `AUTO_MATCH_THRESHOLD = 0.85`: above this, auto-apply the match.
- `REVIEW_THRESHOLD = 0.50`: above this, create a review entry.
- Below 0.50: discard (except AI candidates, which are always kept for
  review but never auto-applied).

### External service isolation

- `fpcalc` is called as a subprocess, not via `pyacoustid` (ADR-0003).
- AcoustID is called via direct HTTP (`httpx`), not via a language wrapper.
- MusicBrainz is called via direct HTTP with a proper User-Agent.
- All external calls have timeouts and graceful error handling.
- Clients never query external services directly — only the server does.

### Tag snapshots and rollback

Every correction records a `TagSnapshot` row with `original_tags` and
`corrected_tags` before applying changes. The `POST /metadata/rollback/{snapshot_id}`
endpoint restores the original tags. This satisfies plan rule 0.1.2.

### Review queue

Candidates between REVIEW_THRESHOLD and AUTO_MATCH_THRESHOLD create a
`MetadataReview` entry in `pending` state. Users approve (selecting a
candidate) or reject via the API. The review stores all candidates so the
user can compare.

## Consequences

- Fingerprinting is optional: the system works without `fpcalc`.
- External services (AcoustID, MusicBrainz) are not required for offline
  operation — the matcher falls back to tags and filename.
- All corrections are reversible via tag snapshots.
- AI suggestions are always reviewed, never auto-applied.
