/**
 * TrackHarbor API client.
 *
 * Thin wrapper around fetch() for the TrackHarbor REST API (v1).
 * All endpoints are relative to the server base URL.
 */

const API_PREFIX = "/api/v1";

/**
 * Origin of the TrackHarbor server (e.g. "http://127.0.0.1:8000").
 * Empty string means same-origin (production deployment behind reverse proxy).
 */
let serverOrigin = "";

/**
 * Bearer token used for authenticated API requests.
 * Set by the AuthContext after a successful pairing/login.
 */
let authToken: string | null = null;

export function setAuthToken(token: string | null): void {
  authToken = token;
}

export function getAuthToken(): string | null {
  return authToken;
}

/**
 * Set the TrackHarbor server origin so API calls route to the correct host.
 * Called by AuthContext when the user enters a server URL on the login page.
 * Pass an empty string to revert to same-origin (relative) requests.
 */
export function setServerOrigin(origin: string): void {
  // Strip trailing slash so concatenation produces clean URLs.
  serverOrigin = origin.replace(/\/+$/, "");
}

export function getServerOrigin(): string {
  return serverOrigin;
}

/**
 * Base URL for endpoints that are NOT under /api/v1 (e.g. /health).
 * Use as the `base` argument to get()/post().
 */
export function serverOriginOnly(): string {
  return serverOrigin;
}

/**
 * Build the full URL for an API path.
 * Used by index.ts streamUrl/exportUrl helpers and by request().
 */
export function apiUrl(path: string): string {
  return `${serverOrigin}${API_PREFIX}${path}`;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  base?: string,
): Promise<T> {
  const resolvedBase = base ?? `${serverOrigin}${API_PREFIX}`;
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (authToken) {
    headers["Authorization"] = `Bearer ${authToken}`;
  }

  const resp = await fetch(`${resolvedBase}${path}`, {
    ...options,
    headers,
  });

  if (!resp.ok) {
    let detail = resp.statusText;
    try {
      const body = await resp.json();
      detail = body.detail || detail;
    } catch {
      // ignore parse error
    }
    throw new ApiError(resp.status, detail);
  }

  if (resp.status === 204) {
    return undefined as T;
  }
  return resp.json() as Promise<T>;
}

export function get<T>(path: string, base?: string): Promise<T> {
  return request<T>(path, { method: "GET" }, base);
}

export function post<T>(path: string, body?: unknown, base?: string): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: body ? JSON.stringify(body) : undefined,
  }, base);
}

export function del<T>(path: string, base?: string): Promise<T> {
  return request<T>(path, { method: "DELETE" }, base);
}

export function put<T>(path: string, body?: unknown, base?: string): Promise<T> {
  return request<T>(path, {
    method: "PUT",
    body: body ? JSON.stringify(body) : undefined,
  }, base);
}

/**
 * Upload a file via multipart/form-data. Does NOT set Content-Type so the
 * browser sets the correct boundary automatically.
 */
export async function uploadFile<T>(
  path: string,
  file: File,
  fieldName = "file",
  base?: string,
): Promise<T> {
  const resolvedBase = base ?? `${serverOrigin}${API_PREFIX}`;
  const headers: Record<string, string> = {};
  if (authToken) {
    headers["Authorization"] = `Bearer ${authToken}`;
  }

  const formData = new FormData();
  formData.append(fieldName, file);

  const resp = await fetch(`${resolvedBase}${path}`, {
    method: "POST",
    headers,
    body: formData,
  });

  if (!resp.ok) {
    let detail = resp.statusText;
    try {
      const body = await resp.json();
      detail = body.detail || detail;
    } catch {
      // ignore parse error
    }
    throw new ApiError(resp.status, detail);
  }

  if (resp.status === 204) {
    return undefined as T;
  }
  return resp.json() as Promise<T>;
}
