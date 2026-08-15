# ADR-0002: Server technology stack decisions

- **Status:** Accepted
- **Date:** 2026-08-13
- **Phase:** S0 (recording); applies to S1–S13

## Context

Plan section 2.1 fixes the initial server technology choices. Several are
narrower or more specific than generic defaults (e.g. "use FFmpeg"). This
ADR records them so later phases implement against the same assumptions and
so deviations require a new ADR.

## Decisions

| Concern | Decision | Phase |
| --- | --- | --- |
| Language | Python | S0 |
| HTTP API | FastAPI | S0 |
| Database | SQLite first; migration path to PostgreSQL | S0 |
| ORM / migrations | SQLAlchemy + Alembic | S0 |
| Job processing | Internal durable `jobs` table first; external queue only if measured | S0 |
| Audio inspection / transcoding | FFmpeg / ffprobe | S1, S6 |
| Fingerprint generation | Chromaprint / `fpcalc` (CLI, not a Python wrapper) | S2 |
| Fingerprint lookup | Direct AcoustID REST API; `pyacoustid` is NOT a core dependency | S2 |
| Metadata | MusicBrainz | S2 |
| Artwork | Cover Art Archive | S3 |
| Ripping | Cyanrip integration first | S5 |
| Streaming protocol | OpenSubsonic | S6 |
| Initial streaming backend | Navidrome behind a replaceable `StreamingBackend` interface | S6 |
| Lyrics provider | LRCLIB | S4 |
| Canonical lyrics format | TrackHarbor-owned, versioned `*.lyrics.json` | S4 |
| Lyrics interchange | LRC import/export (required) + Lyricsfile import/export (optional) | S4 |
| Audio analysis | Pluggable `AudioAnalysisProvider`; Essentia is an optional candidate, not a hard dependency; model/version/licence metadata MUST be recorded with every analysis result | S10 |
| Deployment | Docker Engine + Docker Compose v2 (`docker compose`) only; no Podman/Quadlet-specific deployment support | S0 |
| Reverse proxy | Caddy where public HTTPS is explicitly used | S8 |
| Remote connectivity | Provider abstraction; automatic TrackHarbor/Pangolin-style tunnel first, others optional | S8 |

## Consequences

- **S0 compliance:** The Docker setup already uses `docker compose` (v2).
  No Podman/Quadlet files are added. ✅
- **No `pyacoustid` dependency:** S2 must call AcoustID via HTTP directly
  (e.g. `httpx`) and shell out to `fpcalc` for fingerprint generation.
- **`StreamingBackend` interface:** S6 must define a `StreamingBackend`
  protocol/ABC with Navidrome as the first implementation. The interface
  must remain replaceable so users can swap backends without forking.
- **Canonical lyrics are TrackHarbor-owned:** `*.lyrics.json` is the
  server's canonical, versioned lyrics sidecar. LRC and Lyricsfile are
  import/export formats only — they are not the canonical store. User
  edits land in `*.lyrics.json` and are never silently overwritten
  (plan S4 priority order).
- **Analysis provenance is mandatory:** Every stored analysis result
  carries `analysis_model` (provider/model/version) and licence metadata.
  Re-analysis with a newer model coexists with older results; analysis
  never rewrites MusicBrainz genre (plan S10).
- **PostgreSQL is a future option, not a current target:** Code must avoid
  SQLite-specific SQL in migrations where portable alternatives exist, but
  we do not add a Postgres dependency or CI matrix until a phase requires it.
