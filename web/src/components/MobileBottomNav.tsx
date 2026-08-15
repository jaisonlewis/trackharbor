import { NavLink } from "react-router-dom";
import { useState } from "react";

/**
 * MobileBottomNav — fixed bottom tab bar matching the Android wireframe.
 *
 * 4 tabs: Home, Library, Radio, DL (Downloads).
 * Matches design/wireframes/android.md.
 */
export default function MobileBottomNav() {
  const [moreOpen, setMoreOpen] = useState(false);

  return (
    <>
      {moreOpen && (
        <div className="mobile-sheet-overlay" onClick={() => setMoreOpen(false)}>
          <div className="mobile-sheet" onClick={(e) => e.stopPropagation()}>
            <div className="mobile-sheet-header">
              <span>More</span>
              <button className="mobile-sheet-close" onClick={() => setMoreOpen(false)}>✕</button>
            </div>
            <div className="mobile-sheet-grid">
              <NavLink to="/artists" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Artists</NavLink>
              <NavLink to="/tracks" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Songs</NavLink>
              <NavLink to="/favourites" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Favourites</NavLink>
              <NavLink to="/history" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">History</NavLink>
              <NavLink to="/saved-stations" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Stations</NavLink>
              <NavLink to="/recent" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Recent</NavLink>
              <NavLink to="/genres" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Genres</NavLink>
              <NavLink to="/years" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Years</NavLink>
              <NavLink to="/federation" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Homes</NavLink>
              <NavLink to="/metadata" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Metadata</NavLink>
              <NavLink to="/artwork" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Artwork</NavLink>
              <NavLink to="/merge-albums" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Merge Albums</NavLink>
              <NavLink to="/wantlist" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Wantlist</NavLink>
              <NavLink to="/lyrics" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Lyrics Review</NavLink>
              <NavLink to="/lyrics-editor" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Lyrics Editor</NavLink>
              <NavLink to="/analysis" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Analysis</NavLink>
              <NavLink to="/ripping" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Ripping</NavLink>
              <NavLink to="/exports" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Exports</NavLink>
              <NavLink to="/library-status" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Library Status</NavLink>
              <NavLink to="/users" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Users</NavLink>
              <NavLink to="/connectivity" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Connectivity</NavLink>
              <NavLink to="/playback-settings" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Playback</NavLink>
              <NavLink to="/settings" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Profile</NavLink>
              <NavLink to="/admin" onClick={() => setMoreOpen(false)} className="mobile-sheet-link">Admin</NavLink>
            </div>
          </div>
        </div>
      )}
      <nav className="mobile-bottom-nav">
        <NavLink to="/" end className="mobile-tab">
          <span className="mobile-tab-icon">🏠</span>
          <span className="mobile-tab-label">Home</span>
        </NavLink>
        <NavLink to="/albums" className="mobile-tab">
          <span className="mobile-tab-icon">💿</span>
          <span className="mobile-tab-label">Library</span>
        </NavLink>
        <NavLink to="/radio" className="mobile-tab">
          <span className="mobile-tab-icon">�</span>
          <span className="mobile-tab-label">Radio</span>
        </NavLink>
        <NavLink to="/downloads" className="mobile-tab">
          <span className="mobile-tab-icon">⬇</span>
          <span className="mobile-tab-label">DL</span>
        </NavLink>
        <button className="mobile-tab" onClick={() => setMoreOpen(true)}>
          <span className="mobile-tab-icon">☰</span>
          <span className="mobile-tab-label">More</span>
        </button>
      </nav>
    </>
  );
}
