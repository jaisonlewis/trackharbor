# TrackHarbor Web Reference Client

A free, open-source TypeScript/React PWA that serves as the reference
web client for TrackHarbor.

## Features

- **W0 Foundation**: Vite + React + TypeScript PWA setup
- **W1 Library**: Browse artists, albums, tracks; search
- **W2 Player**: Audio playback with player bar; play history recording
- **W3 Lyrics**: Lyrics display (via API)

## Development

```bash
cd web
npm install
npm run dev
```

The dev server runs on `http://localhost:5173` and proxies `/api` to
the TrackHarbor server at `http://localhost:8000`.

## Build

```bash
npm run build
```

Output is in `dist/`. This is a static PWA that can be served by any
static file server or by the TrackHarbor server itself.

## Architecture

```text
src/
├── api/            API client and type definitions
│   ├── client.ts   fetch() wrapper
│   ├── types.ts    TypeScript interfaces for API models
│   └── index.ts    API endpoint functions
├── components/     Reusable UI components
│   ├── PlayerBar.tsx   bottom playback bar
│   └── TrackList.tsx   sortable track table
├── context/        React context providers
│   └── PlayerContext.tsx  audio playback state
├── pages/          Route pages
│   ├── ArtistsPage.tsx
│   ├── AlbumsPage.tsx
│   ├── ArtistDetailPage.tsx
│   ├── AlbumDetailPage.tsx
│   ├── SearchPage.tsx
│   ├── PlaylistsPage.tsx
│   ├── FavouritesPage.tsx
│   └── HistoryPage.tsx
├── styles/         CSS
│   └── global.css
├── App.tsx         root component with routing
└── main.tsx        entry point
```

## Design Principles

- **Free forever**: no paid features, no ads, no tracking
- **PWA**: installable, works offline (future)
- **Native feel**: dark theme, responsive layout
- **API-driven**: all data comes from the TrackHarbor REST API
- **No Electron/Tauri**: this is a web app, not a native client
