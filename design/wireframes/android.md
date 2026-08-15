# Android Wireframe

## Home

```text
┌──────────────────┐
│ [Home Server] 🔍 👤│
│                    │
│  Good evening       │
│  ┌────────────────┐ │
│  │[cvr] Continue   │ │
│  │Harbor Lights    │ │
│  └────────────────┘ │
│  Library Radio       │
│  [Mix][Party][Sad]…  │
│  Recently Added       │
│  [cvr][cvr][cvr] →   │
│                    │
│  Home  Library  Radio  DL │
└──────────────────┘
```

## Library

```text
┌──────────────────┐
│  Library            │
│  [Albums][Artists]   │
│  [Songs]             │
│  [cvr][cvr]          │
│  [cvr][cvr]          │
│                    │
│  Home  Library  Radio  DL │
└──────────────────┘
```

## Album Detail (pushed, back-chevron replaces tab bar)

```text
┌──────────────────┐
│ ‹                  │
│    [ cover ]        │
│  Amber Static        │
│  Wilder Fields · 2019│
│   ▶    ⤮    ♥        │
│  1 Harbor Lights 3:41│
│  2 Static Bloom  4:02│
│  …                   │
└──────────────────┘
```

## Downloads

```text
┌──────────────────┐
│  Downloads           │
│  ▓▓▓▓░░░░░░  3.4/10GB │
│  [cvr] Amber Static   │
│         Downloaded    │
│  [cvr] Given To Rain   │
│         Downloading 64%│
│  [cvr] Late Night Drive│
│         Queued         │
│  [cvr] Field Recordings│
│         Failed          │
│  ☑ Wi-Fi only            │
│                    │
│  Home  Library  Radio  DL │
└──────────────────┘
```

## Profile / Music Homes (pushed)

```text
┌──────────────────┐          ┌──────────────────┐
│ ‹                  │          │ ‹                  │
│  [avatar]            │  →Homes  │  Music Homes         │
│  Jaison               │          │  ● Home Server        │
│  Administrator         │          │    Online · Local     │
│  Music Homes ›          │          │  ● Family Home         │
│  Playback & Downloads › │          │    Online · Remote    │
│  Sign out                │          │  ○ Lake House           │
│                        │          │    Offline               │
└──────────────────┘          └──────────────────┘
```

Notes:
- Status-bar and gesture-pill colors flip light/dark based on the active skin's `dark` flag — they are the device chrome, not app content, but must still read correctly against every skin.
- All five pushed screens (Album, Now Playing, Lyrics, Profile, Music Homes) hide the bottom tab bar and show a single back-chevron instead.
