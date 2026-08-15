# Architecture Decision Records

| ADR  | Title                                                                            | Status   |
| ---- | -------------------------------------------------------------------------------- | -------- |
| 0001 | [Protocol versioning policy](ADR-0001-protocol-versioning.md)                    | Accepted |
| 0002 | [Server technology stack](ADR-0002-server-technology-stack.md)                   | Accepted |
| 0003 | [Dependency and provider isolation](ADR-0003-dependency-policy.md)               | Accepted |
| 0004 | [S1 canonical library and scanner](ADR-0004-s1-canonical-library-and-scanner.md) | Accepted |
| 0005 | [S2 metadata matching hierarchy](ADR-0005-s2-metadata-matching.md)               | Accepted |
| 0006 | [S3 artwork and Markdown enrichment](ADR-0006-s3-artwork-and-markdown.md)        | Accepted |
| 0007 | [S4 lyrics schema and LRCLIB](ADR-0007-s4-lyrics.md)                             | Accepted |
| 0008 | [S6 streaming and transcoding](ADR-0008-s6-streaming-and-transcoding.md)         | Accepted |
| 0009 | [S7 users and pairing](ADR-0009-s7-users-and-pairing.md)                         | Accepted |
| 0010 | [P1 playback/library API](ADR-0010-p1-playback-library-api.md)                   | Accepted |

## Format

Each ADR is a short Markdown file named `ADR-NNNN-title.md`. Sections:

- **Status:** Proposed / Accepted / Superseded by ADR-NNNN / Deprecated
- **Date:** YYYY-MM-DD
- **Phase:** the plan phase that prompted it (e.g. S0, P0)
- **Context** — why this decision is being made now
- **Decision** — what was decided
- **Consequences** — what follows

ADRs are append-only. Superseding an ADR writes a new ADR that references
the old one; the old one is marked "Superseded by ADR-NNNN".
