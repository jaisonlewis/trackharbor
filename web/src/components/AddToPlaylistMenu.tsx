import { useEffect, useState } from "react";
import { getPlaylists, addTrackToPlaylist, createPlaylist } from "../api";
import type { PlaylistResponse } from "../api/types";

interface AddToPlaylistMenuProps {
  trackId: number;
  /** Optional callback after a track is successfully added. */
  onAdded?: (playlistName: string) => void;
}

/**
 * Dropdown menu that lists all playlists and lets the user add a track
 * to any of them, or create a new playlist on the fly.
 */
export default function AddToPlaylistMenu({ trackId, onAdded }: AddToPlaylistMenuProps) {
  const [open, setOpen] = useState(false);
  const [playlists, setPlaylists] = useState<PlaylistResponse[]>([]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [newName, setNewName] = useState("");

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    setError(null);
    getPlaylists()
      .then(setPlaylists)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)))
      .finally(() => setLoading(false));
  }, [open]);

  // Close on outside click.
  useEffect(() => {
    if (!open) return;
    const handler = (e: MouseEvent) => {
      const el = (e.target as HTMLElement).closest("[data-add-to-playlist]");
      if (!el) setOpen(false);
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [open]);

  const handleAdd = async (playlist: PlaylistResponse) => {
    setBusy(playlist.playlist_id);
    setError(null);
    setSuccess(null);
    try {
      await addTrackToPlaylist(playlist.playlist_id, trackId);
      setSuccess(`Added to "${playlist.name}"`);
      onAdded?.(playlist.name);
      setTimeout(() => setOpen(false), 800);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const handleCreate = async () => {
    const name = newName.trim();
    if (!name) return;
    setBusy(-1);
    setError(null);
    try {
      const pl = await createPlaylist(name);
      await addTrackToPlaylist(pl.playlist_id, trackId);
      setSuccess(`Created "${name}" and added track`);
      onAdded?.(name);
      setNewName("");
      setTimeout(() => setOpen(false), 800);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="download-wrap" data-add-to-playlist>
      <button
        onClick={() => setOpen(!open)}
        className="play-btn"
        title="Add to Playlist"
        aria-label="Add to Playlist"
      >
        {open ? "✕" : "📋"}
      </button>
      {open && (
        <div className="export-menu playlist-menu">
          {loading && <div className="menu-loading">Loading playlists…</div>}
          {error && <div className="menu-error">{error}</div>}
          {success && <div className="menu-success">{success}</div>}
          {!loading && !success && (
            <>
              {playlists.length === 0 ? (
                <div className="menu-empty">No playlists yet — create one below</div>
              ) : (
                playlists.map((pl) => (
                  <button
                    key={pl.playlist_id}
                    onClick={() => handleAdd(pl)}
                    disabled={busy !== null}
                    className="menu-item"
                  >
                    {busy === pl.playlist_id ? "…" : pl.name}
                    <span className="menu-item-meta">{pl.track_count} tracks</span>
                  </button>
                ))
              )}
              <div className="menu-divider" />
              <div className="menu-create">
                <input
                  type="text"
                  placeholder="New playlist name…"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && handleCreate()}
                  className="menu-input"
                />
                <button
                  onClick={handleCreate}
                  disabled={busy !== null || !newName.trim()}
                  className="menu-create-btn"
                >
                  {busy === -1 ? "…" : "Create"}
                </button>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
