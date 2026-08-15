/**
 * ConnectivityPage — remote access / connectivity setup.
 *
 * Shows provider status with enable/disable toggles, generates a QR pairing
 * payload, and lists route hints.
 */
import { useCallback, useEffect, useState } from "react";
import {
  disableConnectivityProvider,
  enableConnectivityProvider,
  generateConnectivityPair,
  getConnectivityStatus,
  getRouteHints,
} from "../api";
import type {
  ConnectivityPairResponse,
  ConnectivityProvider,
  RouteHint,
} from "../api/types";

export default function ConnectivityPage() {
  const [providers, setProviders] = useState<ConnectivityProvider[]>([]);
  const [routeHints, setRouteHints] = useState<RouteHint[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyName, setBusyName] = useState<string | null>(null);

  const [pairing, setPairing] = useState<ConnectivityPairResponse | null>(null);
  const [pairBusy, setPairBusy] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([getConnectivityStatus(), getRouteHints()])
      .then(([status, hints]) => {
        setProviders(status.providers ?? []);
        setRouteHints(hints);
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const toggle = useCallback(
    (provider: ConnectivityProvider) => {
      setBusyName(provider.name);
      setError(null);
      const action = provider.enabled
        ? disableConnectivityProvider(provider.name)
        : enableConnectivityProvider(provider.name);
      action
        .then(() => load())
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setBusyName(null));
    },
    [load],
  );

  const handlePair = useCallback(() => {
    setPairBusy(true);
    setError(null);
    generateConnectivityPair()
      .then(setPairing)
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setPairBusy(false));
  }, []);

  if (loading) return <div className="loading">Loading connectivity…</div>;

  return (
    <div className="page">
      <h1>Connectivity</h1>
      {error && <div className="error">{error}</div>}

      <section className="settings-section">
        <h2>Providers</h2>
        {providers.length === 0 ? (
          <p className="empty">No connectivity providers available.</p>
        ) : (
          <table className="admin-table">
            <thead>
              <tr>
                <th>Provider</th>
                <th>Status</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {providers.map((provider) => (
                <tr key={provider.name}>
                  <td>{provider.name}</td>
                  <td>
                    <span className={`tag${provider.enabled ? " accent" : ""}`}>
                      {provider.enabled ? "Enabled" : "Disabled"}
                    </span>
                  </td>
                  <td>
                    <button
                      className={`admin-btn${provider.enabled ? " danger" : ""}`}
                      onClick={() => toggle(provider)}
                      disabled={busyName === provider.name}
                    >
                      {busyName === provider.name
                        ? "…"
                        : provider.enabled
                          ? "Disable"
                          : "Enable"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="settings-section">
        <h2>Pairing</h2>
        <p className="settings-hint">
          Generate a QR pairing payload to connect a remote device to this server.
        </p>
        <div className="admin-form">
          <button
            className="admin-btn"
            onClick={handlePair}
            disabled={pairBusy}
          >
            {pairBusy ? "Generating…" : "Generate QR Pairing Payload"}
          </button>
        </div>
        {pairing && (
          <div className="scan-result">
            <h3>Pairing Payload</h3>
            {pairing.qr_payload && (
              <div className="health-row">
                <span className="health-key">Payload</span>
                <span className="health-value" style={{ fontFamily: "monospace" }}>
                  {JSON.stringify(pairing.qr_payload)}
                </span>
              </div>
            )}
            {pairing.expires_at && (
              <div className="health-row">
                <span className="health-key">Expires</span>
                <span className="health-value">
                  {new Date(pairing.expires_at).toLocaleString()}
                </span>
              </div>
            )}
            {pairing.server_identity && (
              <>
                <h4>Server Identity</h4>
                <pre className="json-preview">
                  {JSON.stringify(pairing.server_identity, null, 2)}
                </pre>
              </>
            )}
            {pairing.connection_hints && pairing.connection_hints.length > 0 && (
              <>
                <h4>Connection Hints</h4>
                <pre className="json-preview">
                  {JSON.stringify(pairing.connection_hints, null, 2)}
                </pre>
              </>
            )}
          </div>
        )}
      </section>

      <section className="settings-section">
        <h2>Route Hints</h2>
        {routeHints.length === 0 ? (
          <p className="empty">No route hints available.</p>
        ) : (
          <table className="admin-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Provider</th>
                <th>Hint</th>
              </tr>
            </thead>
            <tbody>
              {routeHints.map((hint, i) => (
                <tr key={hint.id ?? i}>
                  <td>{i + 1}</td>
                  <td>{hint.provider}</td>
                  <td style={{ fontFamily: "monospace", fontSize: "0.8125rem" }}>
                    {hint.hint}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
