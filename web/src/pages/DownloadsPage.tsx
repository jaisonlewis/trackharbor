/**
 * DownloadsPage — offline download management.
 *
 * Lists offline downloads with status/progress/format and provides a form
 * to create new downloads.
 */
import { useCallback, useEffect, useState } from "react";
import { createDownload, deleteDownload, getDownloads } from "../api";
import type { OfflineDownload } from "../api/types";

export default function DownloadsPage() {
  const [downloads, setDownloads] = useState<OfflineDownload[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const [itemType, setItemType] = useState("track");
  const [itemId, setItemId] = useState("");
  const [formatProfile, setFormatProfile] = useState("");
  const [creating, setCreating] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getDownloads()
      .then(setDownloads)
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Poll while any download is active.
  useEffect(() => {
    const hasActive = downloads.some(
      (d) => d.status === "running" || d.status === "pending" || d.status === "queued",
    );
    if (!hasActive) return;
    const interval = setInterval(() => {
      getDownloads().then(setDownloads).catch(() => {});
    }, 2000);
    return () => clearInterval(interval);
  }, [downloads]);

  const handleCreate = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      if (!itemId.trim()) return;
      setCreating(true);
      setError(null);
      setMessage(null);
      createDownload({
        item_type: itemType,
        item_id: itemId.trim(),
        format_profile: formatProfile.trim() || undefined,
      })
        .then((dl) => {
          setMessage(`Download ${dl.download_id} created.`);
          setItemId("");
          setFormatProfile("");
          load();
        })
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setCreating(false));
    },
    [itemType, itemId, formatProfile, load],
  );

  const handleDelete = useCallback(
    (id: string) => {
      setBusyId(id);
      deleteDownload(id)
        .then(() => load())
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setBusyId(null));
    },
    [load],
  );

  if (loading) return <div className="loading">Loading downloads…</div>;

  return (
    <div className="page">
      <h1>Downloads</h1>
      {error && <div className="error">{error}</div>}
      {message && <div className="success">{message}</div>}

      <section className="settings-section">
        <h2>Create Download</h2>
        <form className="admin-form" onSubmit={handleCreate}>
          <label className="settings-label">Item type</label>
          <select
            className="text-input"
            value={itemType}
            onChange={(e) => setItemType(e.target.value)}
          >
            <option value="track">Track</option>
            <option value="album">Album</option>
          </select>
          <label className="settings-label">Item ID</label>
          <input
            type="text"
            className="text-input"
            value={itemId}
            onChange={(e) => setItemId(e.target.value)}
            placeholder="Track or album ID"
          />
          <label className="settings-label">Format profile (optional)</label>
          <input
            type="text"
            className="text-input"
            value={formatProfile}
            onChange={(e) => setFormatProfile(e.target.value)}
            placeholder="e.g. opus-128"
          />
          <button className="admin-btn" type="submit" disabled={creating || !itemId.trim()}>
            {creating ? "Creating…" : "Create Download"}
          </button>
        </form>
      </section>

      <section className="settings-section">
        <h2>Offline Downloads</h2>
        {downloads.length === 0 ? (
          <p className="empty">No offline downloads yet.</p>
        ) : (
          <table className="admin-table">
            <thead>
              <tr>
                <th>Download ID</th>
                <th>Item</th>
                <th>Format</th>
                <th>Status</th>
                <th>Progress</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {downloads.map((dl) => {
                const isActive =
                  dl.status === "running" ||
                  dl.status === "pending" ||
                  dl.status === "queued";
                return (
                  <tr key={dl.download_id}>
                    <td>{dl.download_id}</td>
                    <td>
                      {dl.item_type} {dl.item_id}
                    </td>
                    <td>{dl.format_profile ?? "—"}</td>
                    <td>
                      <span className={`tag${isActive ? " accent" : ""}`}>
                        {dl.status ?? "—"}
                      </span>
                    </td>
                    <td>
                      {dl.progress != null ? `${Math.round(dl.progress)}%` : "—"}
                    </td>
                    <td>
                      <button
                        className="admin-btn danger"
                        onClick={() => handleDelete(dl.download_id)}
                        disabled={busyId === dl.download_id}
                      >
                        {busyId === dl.download_id ? "…" : "Delete"}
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
