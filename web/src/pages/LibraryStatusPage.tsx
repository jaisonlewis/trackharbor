/**
 * LibraryStatusPage — library health/status dashboard.
 *
 * Shows library totals, last scan dates, integrity report summary, and
 * buttons to run an integrity scan or create a backup.
 */
import { useCallback, useEffect, useState } from "react";
import {
  createBackup,
  getIntegrityReport,
  getLibraryStatus,
  runIntegrityScan,
} from "../api";
import type { IntegrityReport, LibraryStatus } from "../api/types";

function formatSize(bytes: number): string {
  if (bytes >= 1_000_000_000) return `${(bytes / 1_000_000_000).toFixed(2)} GB`;
  if (bytes >= 1_000_000) return `${(bytes / 1_000_000).toFixed(1)} MB`;
  if (bytes >= 1_000) return `${(bytes / 1_000).toFixed(0)} KB`;
  return `${bytes} B`;
}

function formatDate(value?: string | null): string {
  if (!value) return "—";
  try {
    return new Date(value).toLocaleString();
  } catch {
    return value;
  }
}

export default function LibraryStatusPage() {
  const [status, setStatus] = useState<LibraryStatus | null>(null);
  const [report, setReport] = useState<IntegrityReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([getLibraryStatus(), getIntegrityReport()])
      .then(([s, r]) => {
        setStatus(s);
        setReport(r);
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleScan = useCallback(() => {
    setBusy(true);
    setError(null);
    setMessage(null);
    runIntegrityScan()
      .then((res) => {
        setMessage(`Integrity scan started (started=${String(res.started)}).`);
        load();
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setBusy(false));
  }, [load]);

  const handleBackup = useCallback(() => {
    setBusy(true);
    setError(null);
    setMessage(null);
    createBackup()
      .then(() => setMessage("Backup created."))
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setBusy(false));
  }, []);

  if (loading) return <div className="loading">Loading library status…</div>;

  const mismatches = report?.checksum_mismatches ?? [];
  const missing = report?.missing_files ?? [];

  return (
    <div className="page">
      <h1>Library Status</h1>
      {error && <div className="error">{error}</div>}
      {message && <div className="success">{message}</div>}

      <section className="settings-section">
        <h2>Library Totals</h2>
        <div className="admin-overview-grid">
          <div className="stat-card">
            <div className="stat-card-title">Artists</div>
            <div className="stat-card-value">{status?.total_artists ?? 0}</div>
          </div>
          <div className="stat-card">
            <div className="stat-card-title">Albums</div>
            <div className="stat-card-value">{status?.total_albums ?? 0}</div>
          </div>
          <div className="stat-card">
            <div className="stat-card-title">Tracks</div>
            <div className="stat-card-value">{status?.total_tracks ?? 0}</div>
          </div>
          <div className="stat-card">
            <div className="stat-card-title">Audio Files</div>
            <div className="stat-card-value">{status?.total_audio_files ?? 0}</div>
          </div>
          <div className="stat-card">
            <div className="stat-card-title">Total Size</div>
            <div className="stat-card-value">
              {formatSize(status?.total_file_size ?? 0)}
            </div>
          </div>
        </div>
        <div className="scan-detail-grid">
          <div className="scan-detail-cell">
            <span className="scan-detail-label">Last Scan</span>
            <span className="scan-detail-value">
              {formatDate(status?.last_scan_date)}
            </span>
          </div>
          <div className="scan-detail-cell">
            <span className="scan-detail-label">Last Integrity Scan</span>
            <span className="scan-detail-value">
              {formatDate(status?.last_integrity_scan_date)}
            </span>
          </div>
        </div>
      </section>

      <section className="settings-section">
        <h2>Integrity Report</h2>
        <div className="admin-overview-grid">
          <div className="stat-card">
            <div className="stat-card-title">Checksum Mismatches</div>
            <div className="stat-card-value">{mismatches.length}</div>
          </div>
          <div className="stat-card">
            <div className="stat-card-title">Missing Files</div>
            <div className="stat-card-value">{missing.length}</div>
          </div>
        </div>

        {mismatches.length > 0 && (
          <>
            <h3>Checksum Mismatches</h3>
            <pre className="json-preview">
              {JSON.stringify(mismatches, null, 2)}
            </pre>
          </>
        )}
        {missing.length > 0 && (
          <>
            <h3>Missing Files</h3>
            <pre className="json-preview">
              {JSON.stringify(missing, null, 2)}
            </pre>
          </>
        )}
        {mismatches.length === 0 && missing.length === 0 && (
          <p className="empty">No integrity issues found.</p>
        )}
      </section>

      <section className="settings-section">
        <h2>Maintenance</h2>
        <div className="admin-form">
          <button className="admin-btn" onClick={handleScan} disabled={busy}>
            {busy ? "Running…" : "Run Integrity Scan"}
          </button>
          <button className="admin-btn" onClick={handleBackup} disabled={busy}>
            {busy ? "Creating…" : "Create Backup"}
          </button>
        </div>
      </section>
    </div>
  );
}
