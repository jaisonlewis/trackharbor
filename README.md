# TrackHarbor

An open-source music storage and streaming solution that lets you both organise your owned music and have it streamed anywhere in the world.

TrackHarbor is a self-hosted music archive and playback platform. Import your music, let it canonicalise the collection, enrich metadata, artwork, and lyrics, then stream it from anywhere via responsive web or PWA.

**The filesystem is the durable source of truth.** The database is an index and application state store. Imported audio is copied into application-managed canonical storage — external directories are import sources only.

## Screenshots

### Desktop

<table>
  <tr>
    <td width="50%" align="center"><b>Home</b></td>
    <td width="50%" align="center"><b>Albums</b></td>
  </tr>
  <tr>
    <td><img src="screenshots/home.png" alt="Home" title="Home dashboard"/></td>
    <td><img src="screenshots/albums.png" alt="Albums" title="Album grid with artwork"/></td>
  </tr>
  <tr>
    <td align="center"><b>Artists</b></td>
    <td align="center"><b>Tracks</b></td>
  </tr>
  <tr>
    <td><img src="screenshots/artists.png" alt="Artists" title="Artist browser"/></td>
    <td><img src="screenshots/tracks.png" alt="Tracks" title="Track listing"/></td>
  </tr>
  <tr>
    <td align="center"><b>Radio</b></td>
    <td align="center"><b>Duplicates</b></td>
  </tr>
  <tr>
    <td><img src="screenshots/radio.png" alt="Radio" title="Natural-language radio"/></td>
    <td><img src="screenshots/duplicates.png" alt="Duplicates" title="Duplicate review"/></td>
  </tr>
  <tr>
    <td align="center"><b>Analysis</b></td>
    <td align="center"><b>Connectivity</b></td>
  </tr>
  <tr>
    <td><img src="screenshots/analysis.png" alt="Analysis" title="Music intelligence"/></td>
    <td><img src="screenshots/connectivity.png" alt="Connectivity" title="Remote connectivity"/></td>
  </tr>
  <tr>
    <td align="center"><b>CD Ripping</b></td>
    <td align="center"><b>Admin</b></td>
  </tr>
  <tr>
    <td><img src="screenshots/ripping.png" alt="CD Ripping" title="CD ripping"/></td>
    <td><img src="screenshots/admin.png" alt="Admin" title="Admin panel"/></td>
  </tr>
</table>

### Mobile (PWA)

<table>
  <tr>
    <td width="50%" align="center"><b>Mobile Library</b></td>
    <td width="50%" align="center"><b>Mobile Radio</b></td>
  </tr>
  <tr>
    <td><img src="screenshots/mobile-library.png" alt="Mobile library" title="Mobile library browser"/></td>
    <td><img src="screenshots/mobile-radio.png" alt="Mobile radio" title="Mobile radio"/></td>
  </tr>
</table>

## Features

- **Canonical library & scanner** — Import music into app-managed storage with parallel processing and incremental availability
- **Metadata matching** — Fingerprinting (Chromaprint/AcoustID), MusicBrainz lookup, review queue
- **Artwork** — Cover Art Archive, embedded extraction, ARTIST.md/ALBUM.md sidecars
- **Lyrics** — LRCLIB lookup, LRC sync, sidecar storage, editor
- **Streaming & transcoding** — FFmpeg-based, Opus/MP3 profiles, derived cache, quality selection
- **CD ripping** — Drive detection, disc ID, MusicBrainz lookup, cyanrip integration
- **Users & pairing** — QR pairing, roles (admin, household, guest, child), device management
- **Library browsing** — Artists, albums, tracks, genres, years, search, infinite scroll
- **Playlists & favourites** — Full playlist management, play history, favourites
- **Duplicate detection** — Exact hash and fingerprint matching, quality ranking, quarantine (never deletes), per-file ignore for intentional duplicates across albums
- **Music intelligence** — Audio analysis (BPM, key, moods, styles, valence, arousal), CLAP embeddings, user overrides
- **Radio** — Natural-language queries ("play sad music", "90s rock"), explainable scoring, like/less-like-this feedback, endless queue, saved stations
- **Remote connectivity** — LAN, Cloudflare tunnels, Tailscale, direct HTTPS, P2P/STUN, failover
- **Federation** — Multi-host support, federated search and radio, replication
- **Responsive web/PWA** — Desktop and mobile web UI, installable PWA, offline service worker

## Repository layout

```text
trackharbor/
├── server/      Python FastAPI server
├── web/         React + TypeScript PWA client
├── protocols/   OpenAPI + JSON schemas
├── docs/        Architecture, ADRs, developer guide
├── design/      UI/UX designer handoff (wireframes, tokens, component inventory)
├── packaging/   Docker, deployment profiles
└── .github/     CI workflows
```

## Quick start (development)

```bash
cd server
uv sync
uv run alembic upgrade head
uv run uvicorn trackharbor.app:app --reload
```

Frontend:

```bash
cd web
npm install
npm run dev
```

Or with Docker:

```bash
docker compose -f packaging/docker/docker-compose.yml up
```

See [`docs/developer/getting-started.md`](docs/developer/getting-started.md) for detailed setup.

## Tech stack

- **Backend**: Python, FastAPI, SQLAlchemy, SQLite
- **Frontend**: React, TypeScript, Vite, React Router
- **Audio**: FFmpeg, Chromaprint (fpcalc)
- **External APIs**: MusicBrainz, AcoustID, Cover Art Archive, LRCLIB

## License

Open-source. See repository for details.
