# Component Inventory

Every reusable UI piece in the mockup, with states and behaviors. Names match the logical grouping in `TrackHarbor.dc.html`; map each to a real component in implementation.

---

## Shell / Layout

### AppShell
- Root layout. Holds the mode context (Web / Android / Admin in the mockup; in production this is just "the web app" and "the admin area" of the same app) and the skin wrapper.
- Applies the active skin's `--th-*` variables to everything below it.

### Sidebar (Web)
- Items: Home, Library, Playlists, Music Homes, Favourites, History, Profile, Appearance.
- Active item: filled accent pill (`background: var(--th-accent)`, `color: var(--th-accent-text)`).
- Inactive item: transparent background, `color: var(--th-text)`, hover state should tint with `--th-surface2`.

### Sidebar (Admin)
- Sectioned: **(top-level)** Overview · **Library** (Import & Review, CD Rip, Artwork, Lyrics, Duplicates, Integrity) · **People** (Users, Devices, Connectivity, Federation) · **System** (Analysis & Radio, Storage & Cache, Backup & Restore, Jobs, Server) · Setup Wizard.
- Section labels: 11px uppercase, `--th-text-muted`, non-interactive.

### Mini Player (Web)
- Fixed to viewport bottom, `height: 64px`, `background: var(--th-surface)`, top hairline border.
- Contents: artwork thumb, title/artist, favourite toggle, transport (prev/play-pause/next), progress rail, "Open" affordance to Now Playing.
- Always visible once playback has started; never occludes page content (page has bottom padding to match).

### Bottom Tab Bar (Android)
- 4 tabs: Home, Library, Radio, Downloads. Hidden on pushed detail screens (Album, Now Playing, Lyrics, Profile, Music Homes), which use a back-chevron instead.
- Active tab: icon + label in `--th-accent`; inactive: `--th-text-muted`.

---

## Player Components

### Album Card
- Cover (abstract gradient pattern, see Style Guide), title (1-line clamp), artist/year (1-line clamp, muted).
- Click → Album Detail.

### Track Row
- Index, title, duration, overflow (more) affordance. Hover reveals row actions in production (play, queue, favourite, more).

### Now Playing (full)
- Large artwork, title/artist/album, quality + source badges, seek rail, transport (shuffle, prev, play/pause, next, repeat), tabs for Queue / Lyrics.
- Stream-error banner: `border/text: var(--th-danger)`, Retry + Lower-quality actions. Non-blocking, dismissible via Retry.

### Queue Row
- Drag handle glyph, title (accent-colored + bold when currently playing), artist, optional "Radio" tag (outlined, accent) distinguishing auto-appended tracks from manual queue additions, duration.

### Lyrics Line
- Three states driven by one active-line index: past/future (muted, smaller), active (accent color, larger, bold). Click any line to seek. Fullscreen mode is the same list, centered, larger type, over a full-bleed `--th-bg` layer.

### Radio Prompt / Station Card
- Free-text query input + mood-chip shortcuts (My Mix, Party, Sad, Relax, Focus, Energetic, Forgotten Favourites, Never Played).
- Station card: interpreted query, one-line "matched" explanation, 5 feedback actions (Like, Less like this, More this artist, More this style, Don't use this track), collapsible "Why this station?" explanation.

### Quality Badge / Connection Badge / Music Home Badge
- All rendered as the shared `.tag` / `.tag-outline` pattern — never a bespoke pill per feature.

### Download Indicator
- Status tag: Downloaded / Downloading N% / Queued / Failed, each mapped to accent / muted / border / `--th-danger` respectively.

---

## Admin Components

### Job / Progress Item
- Type, target, status tag, progress text. Status tag colors: Running → accent, Completed → muted outline, Completed with warnings → danger outline.

### Review Comparison (Metadata Review)
- Two-column Before/After block, confidence tag, evidence line, per-item actions (Accept, Choose another edition, Skip) plus bulk actions (Accept high confidence, Commit approved changes).

### Confidence / Provenance Badge
- `.tag-outline` in accent (High) or muted (Needs review) — never a raw color swatch.

### Warning / Health Banner
- Compact, non-blocking, dot + one line + action link. Used on Web Home (admin-only) and Admin Overview.

### User Card / Device Card
- User: name, role tag, last active, device count. Device: name, platform, owner, last seen, Revoke action.

### Provider / Connectivity Status
- Status/Method/Test rows, Test connection + Disable actions. Advanced provider list (LAN/Tunnel/Cloudflare/Tailscale) stays in Admin, never surfaces to family members.

### Storage Meter
- Two distinct sections, never merged: **Canonical Music** (never auto-deleted, shows path + size) vs **Derived Cache** (size + Clear action).

### Duplicate Comparison
- Same-recording group: each copy's format/size, one marked "Keep recommended," actions Keep all / Quarantine selected / Ignore group. No destructive delete without a separate explicit confirmation step (not yet in mockup — flag for implementation).

### Artwork Candidate
- Current (or "None") + N fetched candidates side by side, each with a "Use this" action; local upload always available.

### Integrity Issue Row
- Issue, album, severity tag (`--th-danger` for Warning), Locate action.

### Federation Host Card
- Online dot, name, server ID, URL, capability list, last seen, Remove action. Distinct from the consumer-facing Music Home card — this is the technical/admin view.

### Analysis Inspector
- Per-track drill-down: acoustic facts (BPM/Key/Loudness) as plain rows, perceptual features (valence/arousal/danceability/party) as horizontal bars, mood/style tags, collapsible override form (BPM/Key text inputs + Apply).

---

## Shared

- **Empty/teaching states**: one line of plain language + one action (e.g. "No lyrics found. Add or search again.").
- **Segmented control**: native radio inputs styled as `.seg`/`.seg-opt` — used for Grid/List, Queue/Lyrics tabs, Light/Dark base, and Admin sub-tabs.
- **Dialog**: centered overlay, `--th-surface` panel, `--th-shadow`, title + body + right-aligned actions. Used for stream pairing and would extend to any confirm/destructive flow.
- **Toast/banner**: reserved for meaningful events only (rip completed, integrity warning) — never per-click confirmation spam.
