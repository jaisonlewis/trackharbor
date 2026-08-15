# Style Guide

## Theme

TrackHarbor is **fully skinnable** — see `design-tokens.md`. Every rule below references a `--th-*` token, never a literal color, so it holds true under any preset.

## Color Usage

- **Primary actions**: `var(--th-accent)` fill, `var(--th-accent-text)` label — play buttons, primary CTAs, active nav.
- **Secondary/ghost actions**: transparent background, `1px solid var(--th-border)`, `var(--th-text)` label.
- **Destructive/error states**: `var(--th-danger)` — defined per-skin so it stays legible against that skin's ground (e.g. a warmer red on light skins, a lighter coral on dark ones). Never hardcode a red hex.
- **Status tags reuse the same three roles**: accent (healthy/high-confidence/online), muted outline (neutral/pending/needs-review), danger outline (error/failed/offline). Do not invent a fourth ad-hoc color for a new status — map it onto one of these three.

## Text Hierarchy

1. `var(--th-text)` — primary content (titles, track names, values)
2. `var(--th-text-muted)` — secondary content (labels, metadata, timestamps)

## Component Patterns

### Card
```css
border: 1px solid var(--th-border);
border-radius: var(--th-radius);
background: var(--th-surface); /* or transparent on the Steel preset, which is a line-drawing wireframe style */
padding: 16px;
```

### Large card / panel (dialogs, Appearance preview, Album header)
```css
border-radius: var(--th-radius-lg);
box-shadow: var(--th-shadow); /* dialogs/panels only, not inline cards */
```

### Buttons
```css
/* Primary */
background: var(--th-accent);
color: var(--th-accent-text);
border: none;
border-radius: var(--th-radius);
padding: 10px 18px;
font-weight: 600;

/* Ghost / secondary */
background: transparent;
border: 1px solid var(--th-border);
color: var(--th-text);

/* Icon button */
width: 38px; height: 38px;
border: 1px solid var(--th-border);
border-radius: var(--th-radius);
```

### Inputs
```css
background: var(--th-surface2);
border: 1px solid var(--th-border);
color: var(--th-text);
border-radius: var(--th-radius);
padding: 8px 12px;
```

### Tables
```css
th { color: var(--th-text-muted); font-size: 11px; text-transform: uppercase; border-bottom: 1px solid var(--th-border); }
td { border-bottom: 1px solid var(--th-border); padding: 8px; }
tr:hover { background: var(--th-surface2); }
```

### Tags / badges
```css
display: inline-flex; padding: 3px 10px; border-radius: 6px; font-size: 11px;
/* accent variant */      border: 1px solid var(--th-accent); color: var(--th-accent);
/* muted/outline variant */ border: 1px solid var(--th-border); color: var(--th-text-muted);
/* danger variant */       border: 1px solid var(--th-danger); color: var(--th-danger);
```

### Blueprint corner marks (Steel preset only)
Four `<i class="corner tl/tr/bl/br">` children on a `position: relative` frame, colored via `color: var(--th-text)` at reduced opacity. Gate with the skin's `corners` flag — never render on presets that don't opt in.

## Album / cover art placeholders

Real artwork is a drag-and-drop slot in production. Until art is supplied, covers render as **abstract CSS-gradient placeholders**, one distinct pattern per album (diagonal split, dot pair, stripes, concentric rings, diagonal weave, quadrant, centered circle, corner split), built entirely from `var(--th-accent)` / `var(--th-surface2)` / `var(--th-text-muted)` so they recolor with the active skin. Never substitute real copyrighted album art as a stand-in.

## Layout Patterns

### Web grid
```
┌─────────┬──────────────────────────┐
│ Sidebar │      Main Content        │
│  216px  │      (scrollable)        │
├─────────┴──────────────────────────┤
│         Mini Player (64px)         │
└─────────────────────────────────────┘
```

### Admin grid
```
┌───────────┬────────────────────────┐
│ Sectioned │                        │
│  Sidebar  │      Main Content      │
│  ~210px   │                        │
└───────────┴────────────────────────┘
```

### Android
```
┌──────────────────┐
│   Status bar      │  ← device chrome, flips light/dark with skin
├──────────────────┤
│   Screen content  │
├──────────────────┤
│  Bottom tab bar    │  ← hidden on pushed detail screens
└──────────────────┘
```

### Card grid
```css
display: grid;
grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
gap: 16-20px;
```

## Interaction States

- Hover/pressed states come from the accent (or border) — never the browser default.
- `:focus-visible { outline: 2px solid var(--th-accent); outline-offset: 2px; }` everywhere, including inside device frames.
- Disabled controls: 45% opacity, no hover state.

## Iconography

Thin-stroke (1.5–1.7px) line icons, `stroke="currentColor"`, no filled icon set. Consistent across Web, Admin and Android — do not mix in emoji or a second icon language.

## Accessibility

- Every interactive element needs an accessible name (icon-only buttons especially).
- Contrast: skins must keep `--th-text` on `--th-bg` and `--th-accent-text` on `--th-accent` at ≥ 4.5:1 for body text; a custom skin's accent may need a text-safe "deep" variant for paragraph-sized text rather than the raw accent (see Industry system's ramp guidance if extending the token set).
- No status communicated by color alone — every colored tag/dot carries a text label next to it.
- Minimum touch target 44px on Android regardless of skin's corner radius.

## Responsive Behaviour

- **Desktop (≥1024px)**: full sidebar + labels, multi-column grids.
- **Tablet (640–1024px)**: sidebar condenses, grids drop to 2–3 columns.
- **Mobile web (<640px)**: sidebar becomes a drawer, mini player condenses to title/artist + play/pause, admin tables scroll horizontally or reflow to stacked cards.
- **Android**: the native app, not responsive web — see `page-specifications.md` → Android.
