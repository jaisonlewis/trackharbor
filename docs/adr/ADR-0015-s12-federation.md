# ADR-0015: S12 multi-host / federation support

- **Status:** Accepted
- **Date:** 2026-08-13
- **Phase:** S12

## Context

Plan section S12 requires that two independent TrackHarbor hosts can return
compatible catalogue and radio data, that the same MusicBrainz recording can
be identified as logically equivalent across hosts without merging physical
files, and that one host being offline has no effect on the other.

A key constraint (plan rule) is that **server A must never require credentials
for server B**. Federation must not introduce a trust or credential-sharing
dependency between independent household servers.

## Decisions

### Client-orchestrated federation

Federation is **client-orchestrated**. Each server exposes its own identity,
capabilities, and library data in a portable form. The server stores only a
*registry of pointers* (remote server id + API URL) to other hosts. The
client reads that registry and contacts remote hosts directly using
unauthenticated GET requests. The server never stores credentials for a
remote host and never proxies authenticated requests on a client's behalf.

This satisfies the "no credentials for server B" constraint: the server has
no credentials to share or leak, and a remote host's data is fetched by the
client using only the remote host's own public endpoints.

### Portable logical recording identity

A `LogicalRecordingId` identifies a recording in a host-independent way.
Resolution order (first non-empty wins):

1. **MusicBrainz recording id** (`mbid`) — highest confidence; the same MB id
   on two hosts is the same logical recording.
2. **Acoustic fingerprint** (`fingerprint`) — host-independent audio id.
3. **Normalised metadata** (`metadata`) — a SHA-1 of the normalised
   (artist, album, title, duration-rounded-to-seconds) tuple; a heuristic
   fallback for files without an MB id or fingerprint.

Two tracks with the same logical id are grouped into one
`LogicalRecordingGroup`, but their **physical files are never merged**. Each
host contributes its own `SourceSummary` (host id, track id, quality, codec,
availability) so the client can choose which host to stream from.

### Source-quality summary

Each source carries a `quality` label (`lossless`, `high`, `lossy`) derived
from the codec, plus the codec itself and an `available` flag. The client
uses these to prefer, for example, a FLAC source on host A over an MP3 source
on host B for the same logical recording — without ever copying or merging
the underlying files.

### Federated playlist entries

A `FederatedPlaylistEntry` stores pointers (`host_id`, `playlist_id`,
`track_id`) rather than copied track data, so a federated playlist can
reference recordings living on different hosts. The client resolves these
lazily when playing.

### Host registry

A `federated_hosts` table stores known remote hosts: `server_id` (unique),
`display_name`, `api_url`, `api_version`, `capabilities` (JSON),
`last_seen_at`, `created_at`. The registry starts empty; hosts are added
explicitly via `POST /api/v1/federation/hosts` (upsert by `server_id`).

### Endpoints

- `GET    /api/v1/federation/hosts` — list known hosts (empty initially)
- `POST   /api/v1/federation/hosts` — register a host (upsert)
- `GET    /api/v1/federation/hosts/{server_id}` — get host info
- `DELETE /api/v1/federation/hosts/{server_id}` — remove a host
- `GET    /api/v1/federation/logical/{mb_recording_id}` — logical recording
  group across the local host and registered remote hosts
- `GET    /api/v1/federation/search?q=` — federated search across the local
  library and registered remote hosts

The logical-recording and search endpoints query registered remote hosts with
unauthenticated GET requests via `httpx`. A short per-host timeout (5 s)
ensures one slow or offline host does not block the others. A host that
errors is recorded in the `errors` map of the search response and does not
affect results from other hosts.

### Capability advertisement

The `federation` capability is now advertised as `enabled: true, version: 1`
in `/api/v1/server/capabilities`.

## Consequences

- Two independent hosts return compatible catalogue data via the shared
  logical-recording identity and the federated search endpoint.
- The same MusicBrainz recording is logically equivalent across hosts without
  merging physical files (each host keeps its own sources).
- One host being offline has no effect on the other: offline hosts are
  skipped and recorded in `errors`; the request still succeeds.
- The server never requires credentials for a remote host — only public,
  unauthenticated GET requests are made.
- Federation is additive: a host with no registered peers behaves exactly as
  before (local-only results).
