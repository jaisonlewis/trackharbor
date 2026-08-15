import { useCallback, useEffect, useState } from "react";
import {
  addTrackToPlaylist,
  createPlaylist,
  deletePlaylist,
  getPlaylist,
  getPlaylists,
  removeTrackFromPlaylist,
  search,
} from "../api";
import type { PlaylistDetail, PlaylistResponse, SearchResponse, TrackSummary } from "../api/types";
import { usePlayer } from "../context/PlayerContext";

export default function PlaylistsPage() {
  const [playlists, setPlaylists] = useState<PlaylistResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [newName, setNewName] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);

  const load = useCallback(() => {
    getPlaylists()
      .then(setPlaylists)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    createPlaylist(newName).then(() => {
      setNewName("");
      load();
    });
  };

  const handleDelete = (id: number) => {
    deletePlaylist(id).then(() => {
      if (selectedId === id) setSelectedId(null);
      load();
    });
  };

  if (loading) return <div className="loading">Loading playlists…</div>;

  return (
    <div className="page">
      <h1>Playlists</h1>
      <form onSubmit={handleCreate} className="inline-form">
        <input
          type="text"
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          placeholder="New playlist name…"
          className="text-input"
        />
        <button type="submit">Create</button>
      </form>
      {playlists.length === 0 ? (
        <p className="empty">No playlists yet.</p>
      ) : (
        <ul className="list">
          {playlists.map((p) => (
            <li key={p.playlist_id} className="list-item">
              <button
                className="list-title"
                style={{ background: "none", border: "none", color: "inherit", cursor: "pointer", padding: 0, fontWeight: selectedId === p.playlist_id ? "600" : "400" }}
                onClick={() => setSelectedId(p.playlist_id)}
              >
                {p.name}
              </button>
              <span className="list-meta">{p.track_count} tracks</span>
              <button onClick={() => handleDelete(p.playlist_id)} className="admin-btn danger">Delete</button>
            </li>
          ))}
        </ul>
      )}
      {selectedId && <PlaylistDetailPanel playlistId={selectedId} onChanged={load} />}
    </div>
  );
}

function PlaylistDetailPanel({ playlistId, onChanged }: { playlistId: number; onChanged: () => void }) {
  const [detail, setDetail] = useState<PlaylistDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<TrackSummary[]>([]);
  const [searching, setSearching] = useState(false);
  const { playAlbum } = usePlayer();

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getPlaylist(playlistId)
      .then(setDetail)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoading(false));
  }, [playlistId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleSearch = useCallback(() => {
    if (!searchQuery.trim()) return;
    setSearching(true);
    search(searchQuery)
      .then((res: SearchResponse) => setSearchResults(res.tracks))
      .catch(() => setSearchResults([]))
      .finally(() => setSearching(false));
  }, [searchQuery]);

  const handleAddTrack = useCallback(
    (trackId: number) => {
      addTrackToPlaylist(playlistId, trackId)
        .then(() => {
          load();
          onChanged();
        })
        .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
    },
    [playlistId, load, onChanged],
  );

  const handleRemoveTrack = useCallback(
    (trackId: number) => {
      removeTrackFromPlaylist(playlistId, trackId)
        .then(() => {
          load();
          onChanged();
        })
        .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
    },
    [playlistId, load, onChanged],
  );

  if (loading) return <div className="loading">Loading playlist…</div>;
  if (error) return <div className="error">{error}</div>;
  if (!detail) return null;

  return (
    <div className="scan-result" style={{ marginTop: "1.5rem" }}>
      <h2>{detail.name}</h2>
      <p className="meta">{detail.track_count} tracks</p>

      {detail.tracks.length > 0 && (
        <>
          <button className="admin-btn" onClick={() => playAlbum(detail.tracks as never)} style={{ marginBottom: "0.75rem" }}>
            ▶ Play All
          </button>
          <table className="track-list">
            <thead>
              <tr>
                <th>#</th>
                <th>Title</th>
                <th>Artist</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {detail.tracks.map((track, i) => (
                <tr key={track.track_id}>
                  <td>{i + 1}</td>
                  <td>{track.title}</td>
                  <td>{track.artist ?? "—"}</td>
                  <td>
                    <button className="admin-btn danger" onClick={() => handleRemoveTrack(track.track_id)}>
                      Remove
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      <h3>Add tracks</h3>
      <div className="search-form">
        <input
          className="search-input"
          type="text"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder="Search for tracks to add…"
          onKeyDown={(e) => e.key === "Enter" && handleSearch()}
        />
        <button onClick={handleSearch} disabled={searching}>
          {searching ? "Searching…" : "Search"}
        </button>
      </div>
      {searchResults.length > 0 && (
        <table className="track-list">
          <tbody>
            {searchResults.map((track) => (
              <tr key={track.track_id}>
                <td>{track.title}</td>
                <td>{track.artist ?? "—"}</td>
                <td>
                  <button className="admin-btn" onClick={() => handleAddTrack(track.track_id)}>
                    Add
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
