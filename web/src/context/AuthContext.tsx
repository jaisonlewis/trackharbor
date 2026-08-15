import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { getCapabilities, getServerIdentity, pairDevice } from "../api";
import { setAuthToken, setServerOrigin } from "../api/client";
import type { ServerCapabilities, ServerIdentity } from "../api/types";

const TOKEN_KEY = "trackharbor.device_token";
const SERVER_URL_KEY = "trackharbor.server_url";

interface AuthContextValue {
  /** Device token used as the Bearer token for API calls. */
  token: string | null;
  /** Server URL the client is connected to (defaults to same origin). */
  serverUrl: string;
  /** Server identity, fetched after connecting. */
  serverIdentity: ServerIdentity | null;
  /** Server capabilities, fetched after connecting. */
  serverCapabilities: ServerCapabilities | null;
  /** Username of the authenticated user (from pairing). */
  username: string | null;
  /** Whether an auth/identity request is in progress. */
  loading: boolean;
  /** Error message from the last login/connect attempt. */
  error: string | null;
  /** Log in using a pairing code. */
  login: (code: string, serverUrl?: string) => Promise<void>;
  /** Log out and clear persisted credentials. */
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function defaultServerUrl(): string {
  // Allow a build-time override via Vite env (VITE_TRACKHARBOR_SERVER_URL).
  // In production behind a reverse proxy, same-origin is correct so the
  // default is window.location.origin.
  const envUrl = import.meta.env.VITE_TRACKHARBOR_SERVER_URL as string | undefined;
  if (envUrl) return envUrl.replace(/\/+$/, "");
  if (typeof window !== "undefined") {
    // In development, Vite runs on a high random port. The TrackHarbor
    // server is typically on 127.0.0.1:8000. If we're on a Vite port,
    // default to the standard server port instead of same-origin.
    const port = window.location.port;
    if (port && parseInt(port, 10) > 10000) {
      return `http://${window.location.hostname}:8000`;
    }
    return window.location.origin;
  }
  return "";
}

/**
 * Check if a saved server URL is stale — i.e. it points to the Vite dev
 * server origin rather than the actual TrackHarbor server.
 */
function isStaleServerUrl(saved: string): boolean {
  if (typeof window === "undefined") return false;
  const envUrl = import.meta.env.VITE_TRACKHARBOR_SERVER_URL as string | undefined;
  // If env override is set and saved URL matches window origin, it's stale.
  if (envUrl && saved.replace(/\/+$/, "") === window.location.origin) {
    return true;
  }
  // If saved URL has a high port (>10000), it's likely a Vite port.
  try {
    const u = new URL(saved);
    if (u.port && parseInt(u.port, 10) > 10000) return true;
  } catch {
    // invalid URL — treat as stale
    return true;
  }
  return false;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() =>
    localStorage.getItem(TOKEN_KEY),
  );
  const [serverUrl, setServerUrl] = useState<string>(() => {
    const saved = localStorage.getItem(SERVER_URL_KEY);
    if (saved) {
      // If the saved URL is stale (points to Vite dev server), replace it.
      if (isStaleServerUrl(saved)) {
        const fresh = defaultServerUrl();
        localStorage.setItem(SERVER_URL_KEY, fresh);
        return fresh;
      }
      return saved;
    }
    return defaultServerUrl();
  });
  const [serverIdentity, setServerIdentity] = useState<ServerIdentity | null>(null);
  const [serverCapabilities, setServerCapabilities] =
    useState<ServerCapabilities | null>(null);
  const [username, setUsername] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Keep the API client's Bearer token in sync with state.
  useEffect(() => {
    setAuthToken(token);
  }, [token]);

  // Keep the API client's server origin in sync with state.
  // This ensures all fetch() calls route to the user-configured server
  // instead of the Vite dev server origin.
  useEffect(() => {
    setServerOrigin(serverUrl);
  }, [serverUrl]);

  const fetchServerInfo = useCallback(async () => {
    try {
      const identity = await getServerIdentity();
      setServerIdentity(identity);
    } catch {
      // Identity is best-effort; non-fatal if unavailable.
    }
    try {
      const caps = await getCapabilities();
      setServerCapabilities(caps);
    } catch {
      // Capabilities are best-effort; non-fatal if unavailable.
    }
  }, []);

  // On mount, if we already have a persisted token, refresh server info.
  useEffect(() => {
    if (token) {
      void fetchServerInfo();
    }
    // Only run on mount when a token is already present.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const login = useCallback(
    async (code: string, url?: string) => {
      setLoading(true);
      setError(null);
      const targetUrl = url ?? serverUrl;
      // Set the server origin BEFORE making any API calls so the
      // pairing request routes to the correct server.
      const normalized = targetUrl.replace(/\/+$/, "");
      setServerOrigin(normalized);
      try {
        const resp = await pairDevice(code, "Web Client");
        const newToken = resp.device_token;
        localStorage.setItem(TOKEN_KEY, newToken);
        localStorage.setItem(SERVER_URL_KEY, targetUrl);
        setAuthToken(newToken);
        setToken(newToken);
        setServerUrl(targetUrl);
        setUsername(resp.username);
        await fetchServerInfo();
      } catch (err) {
        const message =
          err instanceof Error ? err.message : "Pairing failed. Please check your code.";
        setError(message);
        throw err;
      } finally {
        setLoading(false);
      }
    },
    [serverUrl, fetchServerInfo],
  );

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY);
    setAuthToken(null);
    setToken(null);
    setUsername(null);
    setServerIdentity(null);
    setServerCapabilities(null);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        token,
        serverUrl,
        serverIdentity,
        serverCapabilities,
        username,
        loading,
        error,
        login,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
