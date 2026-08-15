# ADR-0008: S6 streaming backend and transcoding

- **Status:** Accepted
- **Date:** 2026-08-13
- **Phase:** S6 (basic)

## Context

Plan section S6 requires audio streaming with a replaceable backend
abstraction, original file streaming for LAN, and FFmpeg-based
transcoding for remote profiles. Derived files must not be placed in
the canonical library (plan rule 0.1.3).

## Decisions

### StreamingBackend abstraction

An abstract `StreamingBackend` interface allows replacing the streaming
implementation. The default `LocalStreamingBackend` streams original
files and transcodes via FFmpeg. A Navidrome/OpenSubsonic adapter can
be added later behind the same interface (ADR-0002).

### Original file streaming

For LAN playback, the backend streams the original file directly from
the canonical library. No transcoding is performed, preserving original
quality.

### Transcode profiles

Three profiles are defined:

- `opus_128`: Opus 128kbps for remote/mobile (good quality)
- `opus_64`: Opus 64kbps for low bandwidth
- `mp3_192`: MP3 192kbps for broad compatibility

### Derived file storage

Transcoded files are cached in `derived_data_root/transcode/{hash[:2]}/{hash}/{profile}.{ext}`,
NOT in the canonical music library (plan rule 0.1.3). The cache is
keyed by the source file's SHA-256 hash and profile name, so
re-transcoding only happens when the source changes.

### API endpoints

- `GET /api/v1/stream/{audio_file_id}` — stream original or transcoded
- `GET /api/v1/stream/{audio_file_id}/info` — stream metadata
- `GET /api/v1/stream/profiles` — list transcode profiles

## Consequences

- Original quality is preserved for LAN streaming.
- Remote streaming uses bandwidth-efficient Opus.
- Derived files are separate from the canonical library.
- The backend is replaceable (Navidrome adapter can be added later).
- OpenSubsonic compatibility will be added as a separate adapter.
