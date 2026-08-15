# TrackHarbor Design System — v2 (Skinnable)

This directory documents the actual UI built in the TrackHarbor mockup (`TrackHarbor.dc.html`). It supersedes the original single-dark-theme spec: the interface is now **fully skinnable** — every color, radius and shadow is a CSS custom property, and the product ships with multiple presets plus a user-facing skin editor.

## Directory Structure

```
design/
├── README.md                  — This file
├── design-tokens.md           — Skin token system: 6 presets + custom editor
├── component-inventory.md     — Every UI component, states, behaviors
├── page-specifications.md     — Every screen across Web, Admin and Android
├── style-guide.md             — Styling conventions, patterns, accessibility
└── wireframes/
    ├── login.md
    ├── library.md
    ├── player.md
    ├── radio.md
    ├── admin.md
    └── android.md
```

## Quick Reference

- **Skinning:** Every visual token is a CSS custom property (`--th-*`) set on a single wrapper element. Switching skins is one state change — nothing else in the app references a hardcoded color.
- **Shipped presets:** Steel (light, wireframe corner-marks), Midnight (dark blue-grey), Paper (warm cream), Neon (dark teal), Nightwave (dark navy + coral — matches the original spec's palette), and **Custom** (user picks base light/dark, accent color, corner radius, and toggles corner marks).
- **Layout:** Sidebar + main content + persistent bottom mini-player (Web); tabbed bottom nav + pushed detail screens (Android); sectioned sidebar (Admin).
- **Typography:** System font stack (`system-ui, -apple-system, Segoe UI, sans-serif`).
- **Framework of the mockup:** Design Component (streaming template + logic class); a production implementation would map 1:1 to React/TypeScript components consuming the same token set.

## How to Use This Directory

1. Start with `design-tokens.md` — implement the `--th-*` variable contract and the preset list first; this is what makes every downstream component skin-safe.
2. Read `component-inventory.md` for every reusable piece and its states.
3. Read `page-specifications.md` for the full screen list, per surface (Web / Admin / Android), with the data each screen needs.
4. Use `wireframes/` for layout reference.
5. Check `style-guide.md` for spacing, elevation, and interaction-state conventions.
