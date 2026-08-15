# ADR-0004: S1 canonical library layout and scanner design

- **Status:** Accepted
- **Date:** 2026-08-13
- **Phase:** S1

## Context

Plan section S1 requires a filesystem scanner that discovers audio files,
inspects them with ffprobe, and proposes a canonical organisation. The
scanner must be read-only (plan rule 0.1.2), and the commit must be
reversible. The database must be rebuildable from the library plus
sidecars (plan rule 0.1.1).

## Decisions

### Canonical layout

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

- Artist and album names are sanitised (unsafe filesystem characters
  replaced with `_`).
- Track numbers are zero-padded to 2 digits.
- The extension is preserved from the source file (FLAC stays FLAC, MP3
  stays MP3 — plan rule 0.1.3).

### Scanner design

- `scan_directory()` walks `music_root` recursively, finding files by
  extension (flac, mp3, aac, m4a, ogg, opus, wav, wv, ape, alac).
- Each file is hashed with SHA-256 (streamed in 1 MiB chunks) and
  inspected with `ffprobe` (subprocess, JSON output).
- The scanner **never modifies files**. It only reads.
- Files that fail ffprobe are still included with errors recorded.

### Import manifest

- `build_manifest()` takes a scan result and produces a structured JSON
  manifest with proposed canonical paths for each file.
- The manifest is stored in the `import_manifests` table.
- Each entry records: current path, proposed canonical path, hash, codec,
  duration, tags, artwork presence, and whether a move is needed.

### Commit operation

- `commit_manifest()` with `dry_run=True` only computes the plan.
- `commit_manifest()` with `dry_run=False` executes moves with a
  JSONL commit journal at `music_root/.trackharbor/commit_journal.jsonl`.
- Every move is journaled as `pending` before execution and `done` after.
- `recover_commit()` deduplicates by (source, destination) and reports
  the latest status per move.
- `rollback_commit()` reverses all `done` moves and clears the journal.
- After a successful commit, `metadata.json` sidecars are written per
  album with schema `trackharbor.album_metadata/1`.

### metadata.json sidecar

Contains: artist, album, year, and a list of tracks with canonical paths,
hashes, codecs, durations, titles, and track numbers. This is sufficient
to rebuild the database index from the filesystem alone.

## Consequences

- The scanner is safe to run at any time — it never touches files.
- Moves are journaled and recoverable/rollbackable.
- The database is disposable: `metadata.json` sidecars allow full rebuild.
- `ARTIST.md`, `ALBUM.md`, `cover.jpg`, `*.lyrics.json`, and `*.lrc` are
  part of the canonical layout but are populated by later phases (S3, S4).
