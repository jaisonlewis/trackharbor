# ADR-0011: S5 CD ripping

- **Status:** Accepted
- **Date:** 2026-08-13
- **Phase:** S5

## Context

Plan section S5 requires CD ripping with optical drive detection, disc
identification via MusicBrainz Disc IDs, release candidate selection,
FLAC output, drive offset support, AccurateRip verification, CUE/log
storage, checksums, multi-disc handling, and a job state machine with
pause/error/retry.

The server cannot assume a physical CD drive is present (especially in
containers or CI), so the implementation must degrade gracefully.

## Decisions

### cyanrip as the ripping engine

`cyanrip` is invoked as a subprocess. It is the canonical open-source
CD ripper for this stack and produces FLAC by default, writes CUE
sheets and logs, and performs AccurateRip verification. The wrapper
(`start_rip`) checks for the binary on PATH and raises
`CyanripNotAvailableError` when absent, so the API can report
"cyanrip not available" without crashing.

### MusicBrainz Disc ID

The disc ID is computed locally from the TOC using the SHA-1-based
MusicBrainz specification (first/last track, per-track offsets+lengths,
lead-out offset, Base64-encoded with padding stripped). This lets the
client present release candidates before any audio is ripped.

### Graceful degradation

- `detect_drives()` returns `[]` when no drive is found.
- `read_toc()` raises `NoDiscError` when no disc is present.
- `lookup_disc()` returns `[]` on network failure or no match.
- `start_rip()` raises `CyanripNotAvailableError` when cyanrip is missing.

The API endpoints translate these into appropriate HTTP status codes
(409 for no disc, 200 with an error-state job for missing cyanrip).

### Job state machine

States: `pending -> ripping -> encoding -> done | error | paused`.

- `error` is retryable (transition back to `pending`).
- `paused` is resumable (transition back to `ripping` or `encoding`).

The `rip_jobs` table persists the state, checksums, AccurateRip
results, output path, and error message.

### Output location

Ripped files are written to `derived_data_root/rips/<disc_id>/`, NOT
the canonical music library (plan rule 0.1.3). The client or a later
ingest step moves verified rips into the canonical library.

### Checksums and verification

Each ripped FLAC file is SHA-256 hashed. AccurateRip results (per-track
confidence, accuracy, CRC) are parsed from cyanrip output and stored in
the `rip_jobs.accuraterip` JSON column.

### Multi-disc releases

The `disc_number` parameter on the rip request and the
`ReleaseCandidate.disc_count`/`medium_number` fields support
multi-disc releases. Each disc is a separate rip job.

## Consequences

- Ripping works only when cyanrip and a drive are present; otherwise
  the API reports the missing dependency clearly.
- Disc IDs are computed locally, so identification works offline once
  the TOC is read (MusicBrainz lookup needs network).
- Ripped files live in derived storage until explicitly ingested.
- The job state machine supports pause/retry for long-running rips.
