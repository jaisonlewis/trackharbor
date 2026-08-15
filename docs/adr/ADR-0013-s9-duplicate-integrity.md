# ADR-0013: S9 duplicate detection, integrity, and recovery

- **Status:** Accepted
- **Date:** 2026-08-13
- **Phase:** S9

## Context

Plan section S9 requires the server to detect duplicates, audit library
integrity, and provide backup/recovery — all without ever performing
automatic destructive deletion. Specifically:

- Exact file duplicate detection (same SHA-256 hash).
- Audio fingerprint / same-recording grouping (different codec, different
  release).
- Quality ranking to pick the best copy in a duplicate group.
- User-confirmed cleanup that quarantines rather than deletes.
- Canonical library checksum audit (detect deliberately altered audio).
- Missing-file audit (DB rows with no on-disk file).
- Metadata-history audit (orphaned tag snapshots).
- Backup/export of database and configuration, with restore.

The filesystem remains authoritative (plan rule 0.1.1), and the only
operation that moves files in the canonical library is an explicit,
user-approved commit (rule 0.1.2). Duplicate cleanup must not violate this.

## Decisions

### Analysis subsystem (`trackharbor/analysis/`)

A new `analysis/` package holds the S9 logic, separate from ingest and the
API layer:

- `duplicates.py` — duplicate grouping, quality ranking, quarantine.
- `integrity.py` — checksum, missing-file, and metadata-history audits.
- `backup.py` — database and configuration export/restore.

### Duplicate grouping

Two group kinds are reported:

- **`exact`** — files sharing a `file_hash` (identical contents). Grouped
  by `AudioFile.file_hash`.
- **`same_recording`** — files sharing a `Track` (same logical recording in
  different codecs or releases), excluding pure exact-duplicate groups.
  The `Track` relationship is the current proxy for "same recording"; a
  future acoustic-fingerprint column can refine this grouping under the
  `fingerprint` kind.

### Quality ranking

`rank_quality` sorts files best-first by codec quality
(FLAC > ALAC > APE > WV > WAV > OGG > Opus > MP3 > AAC), then sample rate,
bit depth, file size, and finally a stable id tiebreaker. The top-ranked
file in each group is the `best_file_id` that should be kept; lower-ranked
copies are candidates for quarantine.

### Quarantine, never delete

S9 acceptance: "No duplicate workflow performs automatic destructive
deletion." `quarantine_file` therefore **moves** a file out of the
canonical library into a `.trackharbor-quarantine` directory that is a
sibling of `music_root` (outside the canonical library, per plan rule
0.1.3). The file is never deleted and remains recoverable.

After quarantine:

- `AudioFile.canonical_path` preserves the original canonical location for
  auditability.
- `AudioFile.relative_path` is updated to the **absolute** quarantined path
  (since the file is no longer under `music_root`). Integrity audits
  resolve absolute paths directly and relative paths against `music_root`.

Quarantine is only triggered by an explicit
`POST /api/v1/integrity/duplicates/{id}/quarantine` request.

### Integrity audits

- `audit_checksums` re-hashes every on-disk file and compares against the
  stored `file_hash`. A mismatch means the audio was deliberately altered
  or corrupted (S9 acceptance: "Integrity scan detects deliberately altered
  audio"). Missing files are skipped here (reported separately).
- `audit_missing_files` finds DB rows whose file is absent from disk.
- `audit_metadata_history` finds `TagSnapshot` rows whose `audio_file` no
  longer exists (orphaned metadata history).

All audits are read-only. `run_full_audit` combines them into an
`IntegrityReport`.

### Backup and restore

- `export_database` uses the SQLite online backup API to produce a
  consistent snapshot of the database file (with a file-copy fallback).
- `export_config` serialises the current `Settings` to JSON.
- `restore_database` overwrites the target SQLite file from a backup.

This satisfies the S9 acceptance: "Database/config can be restored."

### API endpoints (`trackharbor/api/integrity.py`)

- `GET /api/v1/integrity/duplicates` — list exact and fingerprint groups.
- `POST /api/v1/integrity/duplicates/{id}/quarantine` — quarantine a file.
- `POST /api/v1/integrity/scan` — run a full integrity scan.
- `GET /api/v1/integrity/report` — return the latest report.
- `POST /api/v1/integrity/backup` — export DB + config.

The router is registered in `api/router.py` alongside the other sub-routers.

## Consequences

- Duplicate cleanup is always user-initiated and non-destructive: files are
  moved to quarantine, never deleted, and remain recoverable.
- Integrity scans detect altered audio and missing files without modifying
  anything.
- The database and configuration can be backed up and restored, satisfying
  the S9 recovery acceptance criterion.
- Quarantined files are tracked in the DB with an absolute `relative_path`
  and the original location preserved in `canonical_path`, so the index
  stays truthful about the filesystem.
- A future acoustic-fingerprint column can extend fingerprint grouping
  without changing the API shape.
