# ADR-0003: Dependency and provider isolation policy

- **Status:** Accepted
- **Date:** 2026-08-13
- **Phase:** S0 (recording); applies to S1–S13

## Context

Plan section 26 (Technology Maintenance and Dependency Policy) fixes rules
that keep external providers replaceable and prevent vendor lock-in. These
rules must be recorded before later phases introduce dependencies, so that
S2 (metadata/fingerprint), S4 (lyrics), S6 (streaming), and S10 (analysis)
implement against the same constraints.

## Decisions

1. **No `pyacoustid` as a required dependency.** Call the AcoustID REST API
   directly (e.g. via `httpx`). `pyacoustid` may be used as an optional
   convenience only, never imported by core code paths.
2. **Lyricsfile is import/export only.** The canonical lyrics sidecar is
   TrackHarbor-owned `*.lyrics.json` (schema `trackharbor.lyrics/1`). Never
   make the database or player depend on Lyricsfile's schema.
3. **No Essentia-specific types in radio/search domain objects.** Radio and
   search use provider-neutral score envelopes. Essentia is an optional
   `AudioAnalysisProvider`, not a core type.
4. **No Navidrome IDs as TrackHarbor canonical IDs.** Navidrome is the
   initial `StreamingBackend` behind an interface; TrackHarbor owns its own
   ID space.
5. **No Podman or Quadlet deployment files.** Docker Engine + Docker
   Compose v2 only.
6. **Pin and test dependencies.** No floating `latest`/`*` ranges. Update
   through CI, not at runtime.
7. **External network providers need timeout/retry/cache/offline.** Every
   external call (MusicBrainz, AcoustID, LRCLIB, Cover Art Archive) must
   degrade gracefully.
8. **Store provider IDs and provenance.** So another provider can replace
   one later without losing data.
9. **Native clients talk to TrackHarbor/OpenSubsonic only.** Clients never
   query MusicBrainz/AcoustID/LRCLIB directly.
10. **Review provider terms before commercial distribution.** The €1 native
    client model does not automatically make every metadata service free
    for unlimited commercial use.

## Consequences

- S2 must implement AcoustID calls via HTTP, not `pyacoustid`.
- S4 must define and version the `trackharbor.lyrics/1` schema; LRC and
  Lyricsfile are adapters on top of it.
- S6 must define a `StreamingBackend` protocol; Navidrome is one impl.
- S10 must define an `AudioAnalysisProvider` protocol; Essentia is one impl.
- All external calls carry provenance metadata (source, version, timestamp).
- CI pins all dependencies; updates are deliberate, not automatic.
