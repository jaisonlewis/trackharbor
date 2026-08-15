# Design Tokens — Skin System

Every visual property in the app reads from a `--th-*` custom property set once, on a single wrapper element (`<div class="th-skin" style="--th-bg:...; --th-accent:...; ...">`). No component ever hardcodes a color, radius or shadow. Swapping the wrapper's variables re-skins the entire product live — Web, Admin and Android alike.

## Token contract

| Token | Purpose |
|---|---|
| `--th-bg` | App background |
| `--th-surface` | Cards, sidebars, the player bar, raised surfaces |
| `--th-surface2` | Secondary/hover surfaces, track progress rails |
| `--th-text` | Primary text |
| `--th-text-muted` | Secondary text, labels, metadata |
| `--th-accent` | Primary action color: play buttons, active nav, links, primary CTAs |
| `--th-accent-text` | Text/icon color placed on top of an `--th-accent` fill |
| `--th-danger` | Errors, failed jobs, destructive states, offline dots |
| `--th-border` | Borders, dividers, hairlines |
| `--th-radius` | Corner radius for buttons, inputs, small cards |
| `--th-radius-lg` | Corner radius for large cards, dialogs, panels |
| `--th-shadow` | Elevation for dialogs and floating panels |

A boolean flag, `corners`, is carried alongside the palette (not as a CSS var, since it toggles markup, not a style) — when true, framed elements grow the four blueprint-style corner registration marks.

## Shipped presets

| Preset | bg | surface | accent | text | radius | corners | Notes |
|---|---|---|---|---|---|---|---|
| **Steel** (default) | `#f2f2f3` | `#ffffff` | `#5980a6` | `#1d1f20` | `0px` | yes | Light wireframe look, matches the Industry system |
| **Midnight** | `#14171a` | `#1c2024` | `#5b9dd9` | `#e8eaec` | `10px` | no | Dark blue-grey, soft cards |
| **Paper** | `#f7f1e6` | `#fffcf6` | `#b0562f` | `#2a2420` | `6px` | no | Warm cream, terracotta accent |
| **Neon** | `#0b0d12` | `#12151c` | `#29e0c0` | `#eef1f6` | `16px` | no | Dark, glowing teal accent, large radii |
| **Nightwave** | `#0f0f1e` | `#1a1a2e` | `#e94560` | `#e0e0e0` | `8px` | no | Dark navy + coral — the original spec's palette, offered as a preset |
| **Custom** | user-picked | derived | user-picked | derived | user-picked (0–24px) | user toggle | See below |

Each preset also carries `surface2`, `textMuted`, `accentText`, `danger`, `border`, `radiusLg` and `shadow` — derived to stay legible against that preset's base (see the full table in the component's preset map).

## Custom skin editor

Exposed on the Appearance screen. Inputs:

- **Base** — Light or Dark (drives derived `bg`/`surface`/`text`/`textMuted`/`border`/`shadow`)
- **Accent color** — native color picker, any hex
- **Corner radius** — 0–24px slider, drives both `--th-radius` and `--th-radius-lg` (+8px)
- **Blueprint corner marks** — checkbox toggle

This is the minimum control set needed for a user to produce a coherent third-party skin without touching code: one hue, one shape language, one light/dark base.

## Implementation notes for engineering

- Treat the preset table as data, not CSS — store it server- or client-side as JSON and apply it via a single `style` object / CSS variable block, exactly as the mockup does.
- Never let a component read a raw hex; always go through the token. This is what makes new presets (or user-submitted skins) a data change, not a code change.
- The one non-token layout constant worth keeping fixed across skins: icon stroke width and the 44px minimum touch target on mobile — skins should not be able to make targets too small.
