import { useCallback, useEffect, useState } from "react";
import {
  addFederationHost,
  federatedSearch,
  getFederationHosts,
  getLogicalRecording,
  removeFederationHost,
} from "../api";
import type {
  FederationHost,
  FederationSearchResult,
  LogicalRecording,
} from "../api/types";

export default function FederationPage() {
  const [hosts, setHosts] = useState<FederationHost[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyHost, setBusyHost] = useState<string | null>(null);

  const [serverId, setServerId] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [apiUrl, setApiUrl] = useState("");
  const [adding, setAdding] = useState(false);

  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<FederationSearchResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [logical, setLogical] = useState<LogicalRecording | null>(null);
  const [logicalLoading, setLogicalLoading] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getFederationHosts()
      .then(setHosts)
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleAdd = useCallback(() => {
    if (!serverId.trim() || !displayName.trim() || !apiUrl.trim()) return;
    setAdding(true);
    setError(null);
    addFederationHost({
      server_id: serverId.trim(),
      display_name: displayName.trim(),
      api_url: apiUrl.trim(),
    })
      .then(() => {
        setServerId("");
        setDisplayName("");
        setApiUrl("");
        load();
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setAdding(false));
  }, [serverId, displayName, apiUrl, load]);

  const handleRemove = useCallback(
    (id: string) => {
      setBusyHost(id);
      setError(null);
      removeFederationHost(id)
        .then(() => load())
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setBusyHost(null));
    },
    [load],
  );

  const handleSearch = useCallback(() => {
    if (!searchQuery.trim()) return;
    setSearching(true);
    setError(null);
    setLogical(null);
    federatedSearch(searchQuery)
      .then(setSearchResults)
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setSearching(false));
  }, [searchQuery]);

  const handleViewSources = useCallback((mbId: string) => {
    setLogicalLoading(true);
    setError(null);
    getLogicalRecording(mbId)
      .then(setLogical)
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setLogicalLoading(false));
  }, []);

  if (loading) return <div className="loading">Loading federation hosts…</div>;

  return (
    <div className="page federation-page">
      <h1>Federation</h1>
      {error && <div className="error">{error}</div>}

      <h2>Hosts</h2>
      {hosts.length === 0 ? (
        <p className="empty">No federated hosts registered.</p>
      ) : (
        <div className="host-grid">
          {hosts.map((host) => (
            <div key={host.server_id} className="host-card">
              <div className="host-card-header">
                <strong>{host.display_name}</strong>
                <span className={`host-status${host.online ? " online" : " offline"}`}>
                  {host.online ? "Online" : "Offline"}
                </span>
              </div>
              <div className="host-meta">
                <div>Server ID: {host.server_id}</div>
                <div>API URL: {host.api_url}</div>
                <div>Capabilities: {host.capabilities.join(", ") || "—"}</div>
                <div>Last seen: {host.last_seen ?? "never"}</div>
              </div>
              <button
                className="admin-btn danger"
                onClick={() => handleRemove(host.server_id)}
                disabled={busyHost === host.server_id}
              >
                {busyHost === host.server_id ? "…" : "Remove"}
              </button>
            </div>
          ))}
        </div>
      )}

      <div className="admin-form">
        <h3>Add Host</h3>
        <label className="settings-label">Server ID</label>
        <input
          className="text-input"
          type="text"
          value={serverId}
          onChange={(e) => setServerId(e.target.value)}
          placeholder="server-uuid"
        />
        <label className="settings-label">Display name</label>
        <input
          className="text-input"
          type="text"
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
          placeholder="My Friend's Server"
        />
        <label className="settings-label">API URL</label>
        <input
          className="text-input"
          type="text"
          value={apiUrl}
          onChange={(e) => setApiUrl(e.target.value)}
          placeholder="https://friend.example/api/v1"
        />
        <button className="admin-btn" onClick={handleAdd} disabled={adding}>
          {adding ? "Adding…" : "Add Host"}
        </button>
      </div>

      <h2>Federated Search</h2>
      <div className="federated-search">
        <div className="search-form">
          <input
            className="search-input"
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search across federated hosts"
            onKeyDown={(e) => {
              if (e.key === "Enter") handleSearch();
            }}
          />
          <button onClick={handleSearch} disabled={searching}>
            {searching ? "Searching…" : "Search"}
          </button>
        </div>
        {searchResults.length > 0 && (
          <div className="federated-results">
            {searchResults.map((result, i) => (
              <button
                key={`${result.mb_recording_id ?? i}-${i}`}
                className="result-item"
                onClick={() =>
                  result.mb_recording_id && handleViewSources(result.mb_recording_id)
                }
              >
                {result.title} — {result.artist}
                {result.album ? ` (${result.album})` : ""}
                <span className="list-meta">
                  {" "}· {result.sources.length} source(s)
                </span>
              </button>
            ))}
          </div>
        )}
        {logicalLoading && <div className="loading">Loading logical recording…</div>}
        {logical && (
          <div className="logical-recording">
            <h3>{logical.title} — {logical.artist}</h3>
            <table className="admin-table">
              <thead>
                <tr>
                  <th>Host</th>
                  <th>Server ID</th>
                  <th>Audio File</th>
                </tr>
              </thead>
              <tbody>
                {logical.sources.map((src, i) => (
                  <tr key={i}>
                    <td>{src.display_name}</td>
                    <td>{src.server_id}</td>
                    <td>{src.audio_file_id ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
