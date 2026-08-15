/**
 * SavedStationsPage — saved radio stations management.
 *
 * Lists saved stations, a create form (name + natural language query),
 * a play button that links to the RadioPage with the query, and a delete button.
 */
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { createSavedStation, deleteSavedStation, getSavedStations } from "../api";
import type { SavedStation } from "../api/types";

export default function SavedStationsPage() {
  const [stations, setStations] = useState<SavedStation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [query, setQuery] = useState("");
  const [creating, setCreating] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getSavedStations()
      .then(setStations)
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      if (!name.trim() || !query.trim()) return;
      setCreating(true);
      setError(null);
      setMessage(null);
      createSavedStation({ name: name.trim(), query: query.trim() })
        .then(() => {
          setName("");
          setQuery("");
          load();
        })
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setCreating(false));
    },
    [name, query, load],
  );

  const handleDelete = useCallback(
    (station: SavedStation) => {
      const id = station.station_id;
      if (id == null) return;
      const idStr = String(id);
      setBusyId(idStr);
      deleteSavedStation(id)
        .then(() => load())
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setBusyId(null));
    },
    [load],
  );

  if (loading) return <div className="loading">Loading saved stations…</div>;

  return (
    <div className="page">
      <h1>Saved Stations</h1>
      {error && <div className="error">{error}</div>}
      {message && <div className="success">{message}</div>}

      <section className="settings-section">
        <h2>Create Station</h2>
        <form className="admin-form" onSubmit={handleCreate}>
          <label className="settings-label">Name</label>
          <input
            type="text"
            className="text-input"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="My Station"
          />
          <label className="settings-label">Natural language query</label>
          <input
            type="text"
            className="text-input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Sad 90s rock, chill vibes…"
          />
          <button
            className="admin-btn"
            type="submit"
            disabled={creating || !name.trim() || !query.trim()}
          >
            {creating ? "Creating…" : "Save Station"}
          </button>
        </form>
      </section>

      <section className="settings-section">
        <h2>Saved Stations</h2>
        {stations.length === 0 ? (
          <p className="empty">No saved stations yet.</p>
        ) : (
          <table className="admin-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Query</th>
                <th>Created</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {stations.map((station, i) => {
                const idStr = station.station_id != null ? String(station.station_id) : `idx-${i}`;
                return (
                  <tr key={idStr}>
                    <td>{station.name}</td>
                    <td>{station.query}</td>
                    <td>
                      {station.created_at
                        ? new Date(station.created_at).toLocaleString()
                        : "—"}
                    </td>
                    <td>
                      <Link
                        className="admin-btn"
                        to={`/radio?q=${encodeURIComponent(station.query)}`}
                      >
                        Play
                      </Link>{" "}
                      <button
                        className="admin-btn danger"
                        onClick={() => handleDelete(station)}
                        disabled={busyId === idStr}
                      >
                        {busyId === idStr ? "…" : "Delete"}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
