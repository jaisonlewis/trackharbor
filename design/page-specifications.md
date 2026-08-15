# Page Specifications

Every screen built in the mockup, grouped by surface. Each entry: purpose, key elements, data it needs.

---

## Navigation Structure

```
Web
├── Home
├── Library (tabs: Albums · Artists · Songs · Genres)
├── Album Detail
├── Playlists
├── Search (exact results + "Create Radio" from a phrase)
├── Radio (station + feedback + explainability)
├── Now Playing (Queue tab / Lyrics tab, fullscreen lyrics)
├── Music Homes (+ pairing dialog)
├── Favourites
├── History
├── Profile
├── Appearance (skin picker + custom editor)
└── Login (server URL + pairing code)

Admin
├── Overview
├── Import & Review
├── CD Rip
├── Artwork
├── Lyrics
├── Duplicates
├── Integrity
├── Users
├── Devices
├── Connectivity
├── Federation
├── Analysis & Radio (+ per-track inspector)
├── Storage & Cache
├── Backup & Restore
├── Jobs
├── Server / Diagnostics
└── Setup Wizard (5 steps: Welcome, Administrator, Library Location, Providers, Review)

Android
├── Home
├── Library (tabs: Albums · Artists · Songs)
├── Album Detail
├── Now Playing
├── Lyrics (fullscreen)
├── Radio
├── Playlists
├── Downloads
├── Profile
└── Music Homes
```

---

## Web

### Home
Continue Listening card, Library Radio mood chips, Recently Added grid. Admin users additionally see a compact "N albums need review" banner linking into Admin.

### Library
Segmented sub-tabs: **Albums** (grid/list toggle, host + format filter chips, sort), **Artists** (card grid: avatar, album/track counts), **Songs** (flat table: title/artist/album/duration), **Genres** (chip list).

### Album Detail
Cover, title/artist/year/edition, action row (Play, Shuffle, Add to Playlist, Favourite, Download), full track list, collapsible "About this copy" (source Music Home, exact codec/bit-depth/sample-rate, rip date, verification, MusicBrainz release ID).

### Playlists
Card grid: cover, name, track count + duration, Shared tag where applicable. (Detail/track-editing view: not yet built — flag for implementation.)

### Search
Single input distinguishing exact library search (Artists/Albums/Tracks sections) from a natural-language phrase, which additionally offers "Create Radio" from that phrase.

### Radio
Query input + mood chips, interpreted station card (query, one-line match explanation, 5 feedback actions, collapsible "Why this station?"), host-scope control.

### Now Playing
Large artwork, transport, seek, quality + source badges, Queue tab (manual vs Radio-appended tracks visually distinguished) and Lyrics tab (line-synced, click-to-seek, fullscreen mode). Demo-only stream-error banner with Retry / Lower quality.

### Music Homes
Card per host (status dot, name, Local/Remote, role), Combined Library toggle, Add Music Home → 3-step pairing dialog (QR → approval wait → Combined Library opt-in).

### Favourites
Flat track table with Play All.

### History
Chronological list: track, artist, relative time.

### Profile
Avatar, role, streaming-quality segmented control, Radio history-learning toggle, Sign out.

### Appearance
Skin preset picker (6 cards with live swatches) + custom editor (base, accent, radius, corner marks) + live preview card. This screen's choice applies globally, immediately, across Web/Admin/Android.

### Login
Server URL + Pairing Code fields, Connect action, then a server-identity card (name, ID, API version, capability tags).

---

## Admin

### Overview
Four compact cards: Library totals, Attention Needed (review/artwork/duplicates/integrity counts), Activity (current jobs), Server (health/storage/remote/backup).

### Import & Review
Scan summary line, one expanded Before/After comparison (with confidence + evidence + per-item actions), table of remaining review items, bulk actions.

### CD Rip
Stage pill-row (No disc → Reading → Recognised → Ripping → Verifying → Completed) with a demo "Advance" control, recognised-disc summary, per-track rip/verify progress bars.

### Artwork
Current vs N fetched candidates side by side, "Use this" per candidate, local upload.

### Lyrics
Status/source/language/offset table for a track, Edit + Refresh-from-source actions.

### Duplicates
One same-recording group: format/size per copy, "Keep recommended" tag, Keep all / Quarantine selected / Ignore group.

### Integrity
Warning count, scan trigger, issue table (issue/album/severity/Locate).

### Users
Table: name, role tag, last active, device count, Add user action.

### Devices
Card grid: name, platform, owner, last seen, Revoke.

### Connectivity
Status/Method/Test summary, Test connection / Disable actions.

### Federation
Host cards (online dot, name, server ID, URL, capabilities, last seen, Remove), Add Host form, one Logical Recording detail (MBID + non-merged source list).

### Analysis & Radio
Library-wide stats + actions, then a per-track inspector: acoustic facts, perceptual feature bars, mood/style tags, collapsible override form.

### Storage & Cache
Canonical Music (never auto-deleted) vs Derived Cache (Clear action) — kept visually distinct.

### Backup & Restore
Server-state-backup summary, Create / Download / Restore actions.

### Jobs
Table: type, target, status tag, progress.

### Server / Diagnostics
Plain-text server facts, Copy diagnostic report / Download logs actions.

### Setup Wizard
5-step horizontal stepper with Back/Next; steps: Welcome, Administrator (name/password), Library Location (path/writable/free space), Providers (MusicBrainz/Cover Art Archive/LRCLIB toggles), Review (summary + Start import).

---

## Android

Same information architecture as Web's core listening surfaces, adapted to a phone frame with a bottom tab bar (Home/Library/Radio/Downloads) and push navigation (Album, Now Playing, Lyrics, Profile, Music Homes) with back-chevrons instead of a persistent tab bar.

- **Home** — Music Home chip, search icon, avatar → Profile, Continue card, mood-chip row, Recently Added horizontal scroll.
- **Library** — segmented Albums/Artists/Songs, same content as Web's Library tabs, phone-column layout.
- **Album Detail** — cover, title/artist/year, action icons, compact track list.
- **Now Playing** — cover, transport, seek, Lyrics/Queue shortcuts.
- **Lyrics** — fullscreen, centered, tap-to-seek.
- **Radio** — mood chips + current station card.
- **Playlists** — flat list: cover, name, track count.
- **Downloads** — storage meter, per-item status tag, Wi-Fi-only toggle.
- **Profile** — avatar, role, links to Music Homes and Playback settings, Sign out.
- **Music Homes** — status list (dot, name, status/mode).
