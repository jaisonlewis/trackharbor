import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getFavourites, removeFavourite } from "../api";
import type { TrackSummary } from "../api/types";
import TrackList from "../components/TrackList";

export default function FavouritesPage() {
  const [tracks, setTracks] = useState<TrackSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    getFavourites()
      .then(setTracks)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleRemove = useCallback(
    (trackId: number) => {
      setBusyId(trackId);
      setError(null);
      removeFavourite(trackId)
        .then(() => load())
        .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
        .finally(() => setBusyId(null));
    },
    [load],
  );

  if (loading) return <div className="loading">Loading favourites…</div>;

  return (
    <div className="page">
      <h1>Favourites</h1>
      {error && <div className="error">{error}</div>}
      {tracks.length === 0 ? (
        <p className="empty">No favourites yet. Click ♥ on any track to add it here.</p>
      ) : (
        <>
          <TrackList tracks={tracks} />
          <h3 style={{ marginTop: "1.5rem" }}>Manage Favourites</h3>
          <table className="track-list">
            <thead>
              <tr>
                <th>Title</th>
                <th>Artist</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {tracks.map((track) => (
                <tr key={track.track_id}>
                  <td>{track.title}</td>
                  <td>
                    {track.artist_id ? (
                      <Link to={`/artists/${track.artist_id}`}>{track.artist ?? "—"}</Link>
                    ) : (
                      (track.artist ?? "—")
                    )}
                  </td>
                  <td>
                    <button
                      className="admin-btn danger"
                      onClick={() => handleRemove(track.track_id)}
                      disabled={busyId === track.track_id}
                    >
                      {busyId === track.track_id ? "…" : "♥ Unfavourite"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}
