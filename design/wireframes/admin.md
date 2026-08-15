# Admin Wireframe

## Shell

```text
┌────────────┬───────────────────────────────────┐
│ Overview   │                                    │
│ ── Library │                                    │
│ Import&Rev │        Active section content       │
│ CD Rip     │                                    │
│ Artwork    │                                    │
│ Lyrics     │                                    │
│ Duplicates │                                    │
│ Integrity  │                                    │
│ ── People  │                                    │
│ Users      │                                    │
│ Devices    │                                    │
│ Connectiv. │                                    │
│ Federation │                                    │
│ ── System  │                                    │
│ Analysis   │                                    │
│ Storage    │                                    │
│ Backup     │                                    │
│ Jobs       │                                    │
│ Server     │                                    │
│ Setup      │                                    │
└────────────┴───────────────────────────────────┘
```

## Overview

```text
┌───────────────┬───────────────┬───────────────┬───────────────┐
│ Library        │ Attention      │ Activity       │ Server ● OK   │
│ 142 artists    │ 2 need review  │ Ripping: Low   │ Storage 61%   │
│ 318 albums     │ 3 missing art  │ Tide trk 4/6   │ Remote: On     │
│ 4,206 tracks   │ 1 dup group    │ Import: 128    │ 3 devices      │
│ 1.2TB          │ 1 integrity    │ files scanned  │ Backup 2d ago  │
└───────────────┴───────────────┴───────────────┴───────────────┘
```

## Import & Review

```text
┌────────────────────────────────────────┐
│ Scanned /music/incoming — 214 files,    │
│ 3 need review.                          │
│                                         │
│ ┌─ Slow Machine ─────────────────────┐ │
│ │ Before          │ After             │ │
│ │ anholt          │ Anholt            │ │
│ │ giventotherain  │ Given To The Rain │ │
│ │ 07 slowmachine  │ Slow Machine — 7  │ │
│ │ Ambiguous edition. Needs review.    │ │
│ │ [Accept][Choose another][Skip]      │ │
│ └─────────────────────────────────────┘ │
│                                         │
│ File          Suggested       Conf.      │
│ 01 harbor…    Harbor Lights…  High        │
│ 03 neontide   Neon Tide — 3   High        │
│ 07 slowmach…  Slow Machine—7  Needs rev.  │
│ [Accept high confidence][Commit approved]│
└────────────────────────────────────────┘
```

## CD Rip

```text
┌────────────────────────────────────────┐
│ [No disc][Reading][Recognised][●Ripping]│
│ [Verifying][Completed]                  │
│                                         │
│ [cover]  Ripping                        │
│          Low Tide                       │
│          Wilder Fields · 2023 · 6 trk   │
│          Undertow      ▓▓▓▓▓▓▓▓▓▓ 100%  │
│          Salt Line      ▓▓▓▓▓▓▓▓▓▓ 100% │
│          Low Tide       ▓▓▓▓▓░░░░░  55% │
│          Driftwood      ░░░░░░░░░░   0% │
│          [Advance (demo)][Reset]        │
└────────────────────────────────────────┘
```

## Federation

```text
┌──────────────────┬──────────────────┬──────────────────┐
│ ● Home Server     │ ● Studio Server   │ ○ Laptop Server   │
│ th-home-a5564a55…  │ th-studio-8f21     │ th-laptop-xyz      │
│ 192.168.1.100:8000  │ studio.local:8000  │ laptop.local:8000  │
│ Online · Now        │ Online · 2h ago    │ Offline · 3d ago   │
│ [Remove]             │ [Remove]            │ [Remove]            │
└──────────────────┴──────────────────┴──────────────────┘

┌─ Add host ──────────────┐   ┌─ Logical recording — Harbor Lights ─┐
│ Server ID   [________]   │   │ MBID mb-rec-4471…                    │
│ Display     [________]   │   │ FLAC — Home Server      lossless ★   │
│ API URL     [________]   │   │ MP3 320 — Studio Server  lossy        │
│ [Register host]           │   └───────────────────────────────────┘
└──────────────────────────┘
```
