# ADR-0001: Protocol versioning policy

- **Status:** Accepted
- **Date:** 2026-08-13
- **Phase:** P0

## Context

TrackHarbor ships a versioned REST API (`/api/*`) and an OpenSubsonic-compatible
surface. Native clients (Android, iOS, macOS, Windows, Linux) and the web client
all depend on these contracts. The plan (section 0.1.10, section 4 P0) requires
that "breaking API changes require explicit version bump" and that the OpenAPI
schema is the source of truth.

Without a clear versioning rule, the server and clients drift, and a client
cannot decide whether it can talk to a given server.

## Decision

The TrackHarbor REST API uses a three-part version `major.minor.patch`
returned by `GET /api/version` and embedded in `ServerIdentity.api_version`:

- **major** — breaking changes. Any change that removes a field, changes a
  field's type or meaning, removes or renames an endpoint, changes an error
  code, or tightens a constraint. Requires a `major` bump. Clients MUST
  negotiate `major` before using the API.
- **minor** — additive changes. New endpoints, new optional fields, new
  capability flags, new error sub-codes. Clients MUST ignore unknown fields
  and unknown capabilities. No client breakage.
- **patch** — bugfixes and documentation changes that do not alter the wire
  contract. No client action required.

The OpenAPI document `protocols/trackharbor-openapi.yaml` is the source of
truth. Its `info.version` mirrors `major.minor.patch`. Generated client
models and conformance fixtures in `test-vectors/` are regenerated from it.

OpenSubsonic compatibility is tracked separately via
`ServerCapabilities.open_subsonic_version` and follows the upstream
OpenSubsonic versioning, not the TrackHarbor REST version.

## Consequences

- Adding a field is a `minor` bump and is safe.
- Removing a field is a `major` bump and requires client updates.
- The server advertises its `major` version in capabilities; clients refuse
  to use a `major` they do not support.
- Conformance tests (`tests/test_openapi_conformance.py`) validate both
  example fixtures and live server responses against the schema, so a
  schema/implementation drift fails CI.
