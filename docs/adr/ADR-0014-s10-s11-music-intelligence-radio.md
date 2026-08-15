# ADR-0014: S10 Music Intelligence and S11 Natural-Language Library Radio

- **Status:** Accepted
- **Date:** 2026-08-13
- **Phase:** S10, S11

## Context

Plan sections S10 and S11 require the server to (a) extract acoustic and
perceptual features from owned audio files and (b) turn natural-language
phrases like "play 90s punk" or "play more like this" into explainable
play queues drawn **only** from the user's own library.

Two hard constraints shape the design:

1. **Analysis is not authoritative metadata.** The filesystem and
   MusicBrainz tags remain the source of truth (plan rule 0.1.1). Analysis
   must never silently rewrite genre/style tags, and users must be able to
   correct classifications.
2. **Radio parsing must be deterministic.** No LLM, no external API call.
   The same phrase must always produce the same structured query, and the
   resulting queue must be explainable (clients can show *why* a track was
   picked).

## Decisions

### S10 — Audio analysis

- **`AudioAnalysisProvider` ABC** (`trackharbor/analysis/analysis_provider.py`)
  with a single method `analyze(path) -> TrackAnalysis`. Implementations
  may wrap a local model or an external service; a `DummyAnalysisProvider`
  derives deterministic values from the file path for tests/development
  with no external dependencies.
- **`TrackAnalysis` dataclass** carries BPM, key, loudness, valence,
  arousal, danceability, party score, mood probabilities, style
  probabilities, an audio embedding, and model version/provenance.
- **Separate storage.** A new `track_analyses` table stores results
  independently of `tracks`/`audio_files`/MusicBrainz tags. A
  `(track_id, model_version)` unique constraint means **re-analysis with a
  newer model coexists with older results** — nothing is overwritten
  across model versions, enabling A/B comparison.
- **User overrides** are stored in an `override` JSON column on the
  analysis row, layered on top of model output by `_analysis_row_to_dict`.
  Overrides are preserved across re-analysis with the same model version
  and never touch authoritative tags.
- **Graceful degradation.** The provider is optional. When no provider is
  configured, `POST /analysis/analyze/{id}` returns `503
  analysis_disabled`; `GET /analysis/{track_id}` still returns existing
  rows or `404`. The server boots and serves the library normally without
  analysis.

### S11 — Library Radio

- **`RadioQuery` DSL** (`trackharbor/radio/__init__.py`) captures every
  dimension from the plan: years/decade, genre, style, mood, valence,
  arousal, danceability, party, BPM range, artist inclusion/exclusion,
  host scope, similarity seed, and continuous mode.
- **Deterministic `parse_query`** maps common phrases without any LLM or
  network call:
  - `"90s punk"` → `year_range(1990,1999)` + `style("punk")`
  - `"sad music"` → `valence_max(0.3)` + `mood("sad")`
  - `"party music"` → `party_min(0.5)` + `danceability_min(0.5)`
  - `"new wave"` → `style("new wave")`
  - `"something sad but energetic"` → `valence_max(0.3)` + `arousal_min(0.6)`
  - `"more like this"` → `more_like_this=True` (the API resolves
    `current_track_id` into `similarity_seed`)
  Unknown words are ignored, so the parser degrades gracefully instead of
  failing.
- **Scoring formula** (transparent and per-track explainable):

      score = query_match + user_preference + similarity
            + novelty + rediscovery
            - recent_track - recent_artist - recent_album
            - less_like_this + bounded_randomness

  Hard constraints (year range, BPM, valence/arousal/danceability/party
  bounds, artist include/exclude) exclude non-matching tracks; tracks
  without analysis are excluded only when an analysis-based constraint is
  active. Soft matches (styles, moods, genres) contribute to ranking.
  Bounded randomness (`±0.05`) is seeded for reproducible sessions.
- **Owned music only.** `generate_queue` loads candidates exclusively from
  the local DB (`Track`/`Album`/`Artist`/`AudioFile`), satisfying the
  "owned music only" acceptance criterion.
- **Sessions** (`RadioSession`) hold the queue, played history, and
  `like`/`less_like_this` feedback. `less_like_this` applies a strong
  demotion so down-voted tracks reliably sink below alternatives, and the
  queue is regenerated on feedback.

### API surface

- `POST /api/v1/analysis/analyze/{audio_file_id}`
- `GET  /api/v1/analysis/{track_id}`
- `POST /api/v1/analysis/{track_id}/override`
- `POST /api/v1/radio/play`
- `POST /api/v1/radio/feedback`
- `GET  /api/v1/radio/session/{id}`
- `POST /api/v1/radio/session/{id}/next`

Capabilities `analysis` and `radio` are advertised as enabled (version
`1`) on `/api/v1/server/capabilities`.

### Migration

`b3c4d5e6f7a8_s10_track_analyses_table` creates `track_analyses` and
**merges** the P1 (`7b44a5639349`) and S12 (`a1b2c3d4e5f6`) Alembic
branches into a single head so the migration chain stays linear.

## Consequences

- Analysis features can power radio, search, and "more like this" without
  risking the integrity of authoritative metadata.
- Multiple model versions can be retained and compared, supporting future
  model upgrades without data loss.
- Radio queues are reproducible (seeded) and explainable; clients can
  render a per-component score breakdown.
- The deterministic parser handles the documented example phrases and
  ignores unknown input rather than failing; richer phrasing can be added
  incrementally without a protocol change.
- Sessions are in-memory (single-process). A future phase can persist them
  to the DB if multi-process durability is required.
