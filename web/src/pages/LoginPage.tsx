import { useState, type FormEvent } from "react";
import { useAuth } from "../context/AuthContext";

export default function LoginPage() {
  const { login, loading, error, serverIdentity, serverCapabilities, serverUrl } =
    useAuth();

  const [urlInput, setUrlInput] = useState(serverUrl);
  const [code, setCode] = useState("");

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await login(code.trim(), urlInput.trim());
    } catch {
      // Error is surfaced via context state.
    }
  };

  // If we already have server identity, show the "Continue" button
  const handleContinue = () => {
    // The auth context already has a token if login succeeded.
    // This button just dismisses the server info panel visually.
    // In a real flow, the AuthGate will render MainApp when token is set.
  };

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-logo">
          <span className="logo-icon">▶</span> TrackHarbor
        </div>
        <div className="login-subtitle">Connect to a Music Home</div>

        <form className="login-form" onSubmit={handleSubmit}>
          <label className="login-label" htmlFor="server-url">
            Server URL
          </label>
          <input
            id="server-url"
            className="text-input"
            type="url"
            value={urlInput}
            onChange={(e) => setUrlInput(e.target.value)}
            placeholder="http://192.168.1.100:8000"
            required
          />

          <label className="login-label" htmlFor="pairing-code">
            Pairing Code
          </label>
          <input
            id="pairing-code"
            className="text-input"
            type="text"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="ABC-123-XYZ"
            required
            autoFocus
          />

          {error && <div className="login-error">{error}</div>}

          <button type="submit" className="login-btn" disabled={loading}>
            {loading ? "Connecting…" : "Connect"}
          </button>
        </form>

        {serverIdentity && (
          <div className="server-info">
            <div className="server-info-row">
              <span className="server-info-label">Name</span>
              <span className="server-info-value">{serverIdentity.display_name}</span>
            </div>
            <div className="server-info-row">
              <span className="server-info-label">Server ID</span>
              <span className="server-info-value">{serverIdentity.server_id}</span>
            </div>
            <div className="server-info-row">
              <span className="server-info-label">API Version</span>
              <span className="server-info-value">
                {serverIdentity.api_version
                  ? `${serverIdentity.api_version.major}.${serverIdentity.api_version.minor}.${serverIdentity.api_version.patch}`
                  : "unknown"}
              </span>
            </div>

            {serverCapabilities && (
              <div className="capability-tags">
                {serverCapabilities.capabilities
                  .filter((cap) => cap.enabled)
                  .map((cap) => (
                    <span key={cap.name} className="tag accent">
                      {cap.name}
                    </span>
                  ))}
              </div>
            )}

            <button className="login-btn continue-btn" onClick={handleContinue}>
              Continue
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
