import { useCallback, useEffect, useState } from "react";
import {
  artworkCoverUrl,
  commitScan,
  createBackup,
  createUser,
  disableConnectivityProvider,
  enableConnectivityProvider,
  generatePairingCode,
  getApiVersion,
  getCapabilities,
  getConnectivityStatus,
  getDuplicateAlbums,
  getRouteHints,
  mergeAlbums,
  mergeAllDuplicateAlbums,
  getDevices,
  getDrives,
  getDuplicates,
  getHealth,
  getIntegrityReport,
  getJob,
  getRipJobs,
  getScanManifest,
  getSettings,
  getUsers,
  listScans,
  cancelScan,
  quarantineDuplicate,
  rebuildLibrary,
  recoverScan,
  rollbackScan,
  revokeDevice,
  runIntegrityScan,
  setMusicRoot,
  startScan,
} from "../api";
import type {
  CommitScanResponse,
  ConnectivityProvider,
  DeviceEntry,
  DuplicateAlbumGroup,
  DuplicateGroup,
  IntegrityReport,
  JobDetail,
  MergeAlbumsResponse,
  MergeAllResponse,
  RipDrive,
  RipJob,
  RouteHint,
  ScanManifest,
  ScanStatusResponse,
  ScannedFileEntry,
  ServerCapabilities,
  ServerSettings,
  UserSummary,
} from "../api/types";
import AnalysisPage from "./AnalysisPage";
import ArtworkReviewPage from "./ArtworkReviewPage";
import FederationPage from "./FederationPage";
import LyricsReviewPage from "./LyricsReviewPage";

type SectionId =
  | "overview"
  | "import"
  | "ripping"
  | "artwork"
  | "lyrics"
  | "duplicates"
  | "merge"
  | "integrity"
  | "users"
  | "devices"
  | "connectivity"
  | "federation"
  | "analysis"
  | "backup"
  | "jobs"
  | "server"
  | "setup";

interface SectionDef {
  id: SectionId;
  label: string;
}

const LIBRARY_SECTIONS: SectionDef[] = [
  { id: "import", label: "Import & Review" },
  { id: "ripping", label: "CD Rip" },
  { id: "artwork", label: "Artwork" },
  { id: "lyrics", label: "Lyrics" },
  { id: "duplicates", label: "Duplicates" },
  { id: "merge", label: "Merge Albums" },
  { id: "integrity", label: "Integrity" },
];

const PEOPLE_SECTIONS: SectionDef[] = [
  { id: "users", label: "Users" },
  { id: "devices", label: "Devices" },
  { id: "connectivity", label: "Connectivity" },
  { id: "federation", label: "Federation" },
];

const SYSTEM_SECTIONS: SectionDef[] = [
  { id: "analysis", label: "Analysis" },
  { id: "backup", label: "Backup" },
  { id: "jobs", label: "Jobs" },
  { id: "server", label: "Server" },
  { id: "setup", label: "Setup" },
];

export default function AdminPage() {
  const [active, setActive] = useState<SectionId>("overview");

  return (
    <div className="admin-page">
      <nav className="admin-sidebar">
        <h2>Admin</h2>
        <button
          className={`admin-nav-item${active === "overview" ? " active" : ""}`}
          onClick={() => setActive("overview")}
        >
          Overview
        </button>
        <div className="admin-nav-section">Library</div>
        {LIBRARY_SECTIONS.map((s) => (
          <button
            key={s.id}
            className={`admin-nav-item${active === s.id ? " active" : ""}`}
            onClick={() => setActive(s.id)}
          >
            {s.label}
          </button>
        ))}
        <div className="admin-nav-section">People</div>
        {PEOPLE_SECTIONS.map((s) => (
          <button
            key={s.id}
            className={`admin-nav-item${active === s.id ? " active" : ""}`}
            onClick={() => setActive(s.id)}
          >
            {s.label}
          </button>
        ))}
        <div className="admin-nav-section">System</div>
        {SYSTEM_SECTIONS.map((s) => (
          <button
            key={s.id}
            className={`admin-nav-item${active === s.id ? " active" : ""}`}
            onClick={() => setActive(s.id)}
          >
            {s.label}
          </button>
        ))}
      </nav>
      <div className="admin-content">
        {active === "overview" && <OverviewSection onNavigate={setActive} />}
        {active === "import" && <ScanSection />}
        {active === "ripping" && <RippingSection />}
        {active === "artwork" && <ArtworkReviewPage />}
        {active === "lyrics" && <LyricsReviewPage />}
        {active === "duplicates" && <DuplicatesSection />}
        {active === "merge" && <MergeAlbumsSection />}
        {active === "integrity" && <IntegritySection />}
        {active === "users" && <UsersSection />}
        {active === "devices" && <DevicesSection />}
        {active === "connectivity" && <ConnectivitySection />}
        {active === "federation" && <FederationPage />}
        {active === "analysis" && <AnalysisPage />}
        {active === "backup" && <BackupSection />}
        {active === "jobs" && <JobsSection />}
        {active === "server" && <HealthSection />}
        {active === "setup" && <SetupSection />}
      </div>
    </div>
  );
}

// ---------- Overview ----------

function OverviewSection({ onNavigate: _onNavigate }: { onNavigate: (s: SectionId) => void }) {
  const [users, setUsers] = useState<UserSummary[]>([]);
  const [dups, setDups] = useState<DuplicateGroup[]>([]);
  const [integrity, setIntegrity] = useState<IntegrityReport | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    Promise.allSettled([
      getUsers(),
      getDuplicates(),
      getIntegrityReport(),
    ])
      .then(([u, d, i]) => {
        if (u.status === "fulfilled") setUsers(u.value);
        if (d.status === "fulfilled") setDups(d.value);
        if (i.status === "fulfilled") setIntegrity(i.value);
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="loading">Loading overview…</div>;

  const dupCount = dups?.length ?? 0;
  const mismatchCount = integrity?.checksum_mismatches?.length ?? 0;
  const missingCount = integrity?.missing_files?.length ?? 0;
  const attentionCount = Number(dupCount + mismatchCount + missingCount) || 0;

  return (
    <>
      <h1>Overview</h1>
      <div className="admin-overview-grid">
        <div className="stat-card">
          <div className="stat-card-title">Library</div>
          <div className="stat-card-value">{users.length}</div>
          <div className="stat-card-sub">users</div>
        </div>
        <div className="stat-card">
          <div className="stat-card-title">Attention</div>
          <div className="stat-card-value">{attentionCount}</div>
          <div className="stat-card-sub">
            {dupCount} dup groups · {mismatchCount} checksum · {missingCount} missing
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-card-title">Activity</div>
          <div className="stat-card-value">—</div>
          <div className="stat-card-sub">No active jobs</div>
        </div>
        <div className="stat-card">
          <div className="stat-card-title">Server</div>
          <div className="stat-card-value">● OK</div>
          <div className="stat-card-sub">{users.length} users</div>
        </div>
      </div>
      <p style={{ color: "var(--th-text-muted)", fontSize: "0.8125rem" }}>
        Use the sidebar to navigate to specific management sections.
      </p>
    </>
  );
}

// ---------- Server Health ----------

function HealthSection() {
  const [health, setHealth] = useState<Record<string, unknown> | null>(null);
  const [caps, setCaps] = useState<ServerCapabilities | null>(null);
  const [apiVersion, setApiVersion] = useState<string | null>(null);  // formatted "major.minor.patch"
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    Promise.allSettled([getHealth(), getCapabilities(), getApiVersion()])
      .then(([h, c, v]) => {
        if (h.status === "fulfilled") setHealth(h.value as unknown as Record<string, unknown>);
        if (c.status === "fulfilled") setCaps(c.value);
        if (v.status === "fulfilled") {
          const av = v.value;
          setApiVersion(`${av.major}.${av.minor}.${av.patch}`);
        }
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="loading">Loading health…</div>;
  if (error) return <div className="error">{error}</div>;

  return (
    <div>
      <h1>Server</h1>
      <div className="health-status">
        {health &&
          Object.entries(health).map(([key, value]) => (
            <div key={key} className="health-row">
              <span className="health-key">{key}</span>
              <span className="health-value">{String(value)}</span>
            </div>
          ))}
        {apiVersion && (
          <div className="health-row">
            <span className="health-key">API Version</span>
            <span className="health-value">{apiVersion}</span>
          </div>
        )}
      </div>

      <h3>Capabilities</h3>
      {caps && (
        <div className="capability-tags" style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
          {caps.capabilities.map((cap) => (
            <span
              key={cap.name}
              className={`capability-badge${cap.enabled ? " enabled" : ""}`}
            >
              {cap.name} {cap.version ? `v${cap.version}` : ""}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

// ---------- Jobs ----------

function JobsSection() {
  const [jobId, setJobId] = useState("");
  const [job, setJob] = useState<JobDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleLookup = useCallback(() => {
    if (!jobId.trim()) return;
    setLoading(true);
    setError(null);
    getJob(jobId.trim())
      .then(setJob)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoading(false));
  }, [jobId]);

  return (
    <div>
      <h1>Jobs</h1>
      <div className="admin-form">
        <label className="settings-label">Job ID</label>
        <input
          type="text"
          className="text-input"
          value={jobId}
          onChange={(e) => setJobId(e.target.value)}
          placeholder="Enter a job ID"
        />
        <button className="admin-btn" onClick={handleLookup} disabled={loading}>
          {loading ? "Looking up…" : "Look up Job"}
        </button>
      </div>
      {error && <div className="error">{error}</div>}
      {job && (
        <div className="scan-result">
          <h3>Job Detail</h3>
          <pre className="json-preview">
            {JSON.stringify(job, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}

// ---------- Scan / Import ----------

function ScanSection() {
  const [settings, setSettings] = useState<ServerSettings | null>(null);
  const [libraryRoot, setLibraryRoot] = useState("");
  const [sourcePath, setSourcePath] = useState("");
  const [scans, setScans] = useState<ScanStatusResponse[]>([]);
  const [selectedScanId, setSelectedScanId] = useState<string | null>(null);
  const [manifest, setManifest] = useState<ScanManifest | null>(null);
  const [commitResult, setCommitResult] = useState<CommitScanResponse | null>(null);
  const [dryRun, setDryRun] = useState(true);
  const [autoImport, setAutoImport] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [fileFilter, setFileFilter] = useState("");
  const [showOnlyMoves, setShowOnlyMoves] = useState(false);
  const [showRawManifest, setShowRawManifest] = useState(false);

  // Load settings + existing scans on mount.
  const refreshScans = useCallback(() => {
    listScans().then(setScans).catch(() => {});
  }, []);

  useEffect(() => {
    getSettings()
      .then((s) => {
        setSettings(s);
        if (s.music_root) setLibraryRoot(s.music_root);
      })
      .catch(() => {});
    refreshScans();
  }, [refreshScans]);

  // Poll while any scan is running.
  useEffect(() => {
    const hasRunning = scans.some((s) => s.state === "running" || s.state === "pending");
    if (!hasRunning) return;
    const interval = setInterval(refreshScans, 1000);
    return () => clearInterval(interval);
  }, [scans, refreshScans]);

  // Auto-load manifest when a scan is selected.
  useEffect(() => {
    if (!selectedScanId) {
      setManifest(null);
      setCommitResult(null);
      return;
    }
    setManifest(null);
    setCommitResult(null);
    getScanManifest(selectedScanId)
      .then(setManifest)
      .catch(() => {});
  }, [selectedScanId]);

  const handleSetLibraryRoot = useCallback(() => {
    if (!libraryRoot.trim()) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    setMusicRoot(libraryRoot.trim())
      .then((res) => {
        setMessage(
          `Library root set to ${res.music_root}${res.created ? " (directory created)" : ""}.`,
        );
        getSettings().then(setSettings).catch(() => {});
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setBusy(false));
  }, [libraryRoot]);

  const handleStartScan = useCallback(() => {
    setError(null);
    setMessage(null);
    startScan(sourcePath || undefined, autoImport)
      .then((res) => {
        setMessage(
          autoImport
            ? `Import #${res.scan_run_id} started — files will appear in your library as they are processed.`
            : `Scan #${res.scan_run_id} started — scanning in background.`,
        );
        refreshScans();
        setSelectedScanId(String(res.scan_run_id));
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
  }, [sourcePath, refreshScans]);

  const handleCancelScan = useCallback((scanId: string) => {
    cancelScan(scanId)
      .then(() => refreshScans())
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
  }, [refreshScans]);

  const handleCommit = useCallback(() => {
    if (!selectedScanId) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    setCommitResult(null);
    commitScan(selectedScanId, dryRun)
      .then((res) => {
        setCommitResult(res);
        setMessage(
          `Commit ${res.dry_run ? "(dry-run) " : ""}complete — ${res.move_count} moved, ${res.skip_count} skipped.`,
        );
        refreshScans();
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setBusy(false));
  }, [selectedScanId, dryRun, refreshScans]);

  const handleRebuild = useCallback(() => {
    setBusy(true);
    setError(null);
    setMessage(null);
    rebuildLibrary()
      .then((res) => setMessage(`Rebuild complete (rebuilt=${String(res.rebuilt)}).`))
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setBusy(false));
  }, []);

  const handleRecover = useCallback(() => {
    setBusy(true);
    setError(null);
    setMessage(null);
    recoverScan()
      .then((res) => setMessage(`Recover: status=${res.status}.`))
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setBusy(false));
  }, []);

  const handleRollback = useCallback(() => {
    setBusy(true);
    setError(null);
    setMessage(null);
    rollbackScan()
      .then((res) => setMessage(`Rollback: ${res.reversed} reversed.`))
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setBusy(false));
  }, []);

  const libraryRootConfigured = settings?.music_root != null;
  const selectedScan = scans.find((s) => String(s.scan_run_id) === selectedScanId);

  // Filter manifest files.
  const filteredFiles = manifest?.files.filter((f) => {
    if (showOnlyMoves && !f.needs_move) return false;
    if (fileFilter.trim()) {
      const q = fileFilter.toLowerCase();
      return (
        f.metadata.artist.toLowerCase().includes(q) ||
        f.metadata.album.toLowerCase().includes(q) ||
        f.metadata.title.toLowerCase().includes(q) ||
        f.relative_path.toLowerCase().includes(q) ||
        f.canonical_path.toLowerCase().includes(q)
      );
    }
    return true;
  }) ?? [];

  const moveCount = manifest?.files.filter((f) => f.needs_move).length ?? 0;
  const artworkCount = manifest?.files.filter((f) => f.has_embedded_artwork).length ?? 0;
  const errorFiles = manifest?.files.filter((f) => f.errors.length > 0) ?? [];

  // Format helpers.
  const formatDuration = (s: number | null) => {
    if (s == null) return "—";
    const m = Math.floor(s / 60);
    const sec = Math.floor(s % 60);
    return `${m}:${sec.toString().padStart(2, "0")}`;
  };
  const formatSize = (b: number) => {
    if (b > 1_000_000) return `${(b / 1_000_000).toFixed(1)} MB`;
    if (b > 1_000) return `${(b / 1_000).toFixed(0)} KB`;
    return `${b} B`;
  };

  return (
    <div>
      <h1>Import & Review</h1>

      {/* --- Library Root Configuration --- */}
      <div className="settings-section">
        <h2>Library Root</h2>
        <p className="settings-hint">
          This is the TrackHarbor-managed directory where your music collection will be stored.
          Imported files are copied here and organized by the app. This directory is fully
          managed by TrackHarbor — do not manually edit files inside it.
        </p>
        <div className="admin-form">
          <label className="settings-label">Canonical music directory</label>
          <input
            type="text"
            className="text-input"
            value={libraryRoot}
            onChange={(e) => setLibraryRoot(e.target.value)}
            placeholder="C:\Music\TrackHarbor or /home/user/music"
          />
          <button className="admin-btn" onClick={handleSetLibraryRoot} disabled={busy || !libraryRoot.trim()}>
            {libraryRootConfigured ? "Update Library Root" : "Set Library Root"}
          </button>
        </div>
        {libraryRootConfigured && (
          <p className="settings-status ok">
            Current library root: <code>{settings?.music_root}</code>
          </p>
        )}
        {!libraryRootConfigured && (
          <p className="settings-status warn">
            No library root configured. You must set one before importing music.
          </p>
        )}
      </div>

      {/* --- Import Source --- */}
      <div className="settings-section">
        <h2>Import Music</h2>
        <p className="settings-hint">
          Scan an external folder to import music from. With auto-import enabled,
          files are copied into the library root and indexed automatically as they
          are scanned — you can browse and play music while the import continues.
          The original files are never modified or deleted.
        </p>
        <div className="admin-form">
          <label className="settings-label">Import source folder (external)</label>
          <input
            type="text"
            className="text-input"
            value={sourcePath}
            onChange={(e) => setSourcePath(e.target.value)}
            placeholder="D:\My Music or /media/usb/rips"
          />
          <label className="settings-label inline">
            <input
              type="checkbox"
              checked={autoImport}
              onChange={(e) => setAutoImport(e.target.checked)}
            />{" "}
            Auto-import (copy files to library as they're scanned)
          </label>
          <button
            className="admin-btn"
            onClick={handleStartScan}
            disabled={!libraryRootConfigured}
            title={!libraryRootConfigured ? "Set a library root first" : undefined}
          >
            {autoImport ? "Start Import" : "Start Scan"}
          </button>
        </div>
        {!libraryRootConfigured && (
          <p className="settings-status warn">
            Set a library root above before scanning.
          </p>
        )}
        {!autoImport && (
          <p className="settings-hint">
            Preview mode: files are scanned read-only. Use the commit button after
            the scan completes to copy files into the library.
          </p>
        )}
      </div>

      {/* --- Scan Runs List --- */}
      <div className="settings-section">
        <h2>Scan Runs</h2>
        {scans.length === 0 ? (
          <p className="settings-hint">No scans yet. Start one above.</p>
        ) : (
          <div className="scan-list">
            {scans.map((scan) => {
              const isRunning = scan.state === "running" || scan.state === "pending";
              return (
                <div
                  key={scan.scan_run_id}
                  className={`scan-list-item${String(scan.scan_run_id) === selectedScanId ? " selected" : ""}`}
                  onClick={() => setSelectedScanId(String(scan.scan_run_id))}
                >
                  <div className="scan-list-info">
                    <span className="scan-list-id">#{scan.scan_run_id}</span>
                    <span className={`scan-list-state state-${scan.state}`}>{scan.state}</span>
                    <span className="scan-list-source">{scan.music_root}</span>
                    {isRunning ? (
                      <span className="scan-list-files">
                        <span className="scan-progress-spinner inline" />
                        {scan.files_scanned} scanned
                        {scan.files_imported > 0 && (
                          <span className="scan-list-imported"> · {scan.files_imported} imported</span>
                        )}
                        {scan.files_skipped > 0 && (
                          <span className="scan-list-skipped"> · {scan.files_skipped} skipped</span>
                        )}
                      </span>
                    ) : (
                      <span className="scan-list-files">
                        {scan.file_count} files
                        {scan.files_imported > 0 && (
                          <span className="scan-list-imported"> · {scan.files_imported} imported</span>
                        )}
                      </span>
                    )}
                    <span className="scan-list-date">
                      {scan.created_at ? new Date(scan.created_at).toLocaleString() : ""}
                    </span>
                  </div>
                  {isRunning && (
                    <button
                      className="admin-btn danger small"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleCancelScan(String(scan.scan_run_id));
                      }}
                    >
                      Cancel
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* --- Selected Scan Detail --- */}
      {selectedScan && (
        <div className="settings-section">
          <h2>Scan #{selectedScan.scan_run_id} Details</h2>

          {/* Live progress for running scans */}
          {(selectedScan.state === "running" || selectedScan.state === "pending") && (
            <div className="scan-live-progress">
              <div className="scan-progress">
                <div className="scan-progress-spinner" />
                <span>
                  Processing… {selectedScan.files_scanned} files scanned
                  {selectedScan.files_imported > 0 && ` · ${selectedScan.files_imported} imported`}
                  {selectedScan.files_skipped > 0 && ` · ${selectedScan.files_skipped} skipped`}
                </span>
              </div>
              {selectedScan.current_path && (
                <div className="scan-current-file">
                  Current: <code>{selectedScan.current_path}</code>
                </div>
              )}
            </div>
          )}

          {/* Scan metadata */}
          <div className="scan-detail-grid">
            <div className="scan-detail-cell">
              <span className="scan-detail-label">State</span>
              <span className={`scan-list-state state-${selectedScan.state}`}>{selectedScan.state}</span>
            </div>
            <div className="scan-detail-cell">
              <span className="scan-detail-label">Source</span>
              <span className="scan-detail-value">{selectedScan.music_root}</span>
            </div>
            <div className="scan-detail-cell">
              <span className="scan-detail-label">Files Found</span>
              <span className="scan-detail-value">
                {selectedScan.state === "completed" ? selectedScan.file_count : selectedScan.files_scanned}
              </span>
            </div>
            <div className="scan-detail-cell">
              <span className="scan-detail-label">Created</span>
              <span className="scan-detail-value">
                {selectedScan.created_at ? new Date(selectedScan.created_at).toLocaleString() : "—"}
              </span>
            </div>
            <div className="scan-detail-cell">
              <span className="scan-detail-label">Finished</span>
              <span className="scan-detail-value">
                {selectedScan.finished_at ? new Date(selectedScan.finished_at).toLocaleString() : "—"}
              </span>
            </div>
            {selectedScan.error && (
              <div className="scan-detail-cell full">
                <span className="scan-detail-label">Error</span>
                <span className="scan-detail-value error">{selectedScan.error}</span>
              </div>
            )}
          </div>

          {/* Summary stats from manifest */}
          {manifest && manifest.files.length > 0 && (
            <div className="scan-stats">
              <div className="scan-stat">
                <span className="scan-stat-num">{manifest.files.length}</span>
                <span className="scan-stat-label">Files</span>
              </div>
              <div className="scan-stat">
                <span className="scan-stat-num">{moveCount}</span>
                <span className="scan-stat-label">Need Move</span>
              </div>
              <div className="scan-stat">
                <span className="scan-stat-num">{artworkCount}</span>
                <span className="scan-stat-label">With Artwork</span>
              </div>
              <div className="scan-stat">
                <span className="scan-stat-num">{errorFiles.length}</span>
                <span className="scan-stat-label">With Errors</span>
              </div>
              {Object.entries(manifest.summary.codecs ?? {}).map(([codec, count]) => (
                <div key={codec} className="scan-stat">
                  <span className="scan-stat-num">{count}</span>
                  <span className="scan-stat-label">{codec.toUpperCase()}</span>
                </div>
              ))}
            </div>
          )}

          {/* Commit controls */}
          {selectedScan.state === "completed" && (
            <div className="admin-form">
              <label className="settings-label">
                <input
                  type="checkbox"
                  checked={dryRun}
                  onChange={(e) => setDryRun(e.target.checked)}
                />{" "}
                Dry run (preview moves without executing)
              </label>
              <button
                className="admin-btn"
                onClick={handleCommit}
                disabled={busy}
              >
                {dryRun ? "Preview Commit" : "Commit Import"}
              </button>
            </div>
          )}

          {/* Commit results */}
          {commitResult && (
            <div className="commit-result">
              <h3>Commit Result {commitResult.dry_run && "(Dry Run)"}</h3>
              <div className="scan-stats">
                <div className="scan-stat">
                  <span className="scan-stat-num">{commitResult.move_count}</span>
                  <span className="scan-stat-label">Moved</span>
                </div>
                <div className="scan-stat">
                  <span className="scan-stat-num">{commitResult.skip_count}</span>
                  <span className="scan-stat-label">Skipped</span>
                </div>
                <div className="scan-stat">
                  <span className="scan-stat-num">{commitResult.sidecars_written.length}</span>
                  <span className="scan-stat-label">Sidecars</span>
                </div>
                <div className="scan-stat">
                  <span className="scan-stat-num">{commitResult.errors.length}</span>
                  <span className="scan-stat-label">Errors</span>
                </div>
              </div>
              {commitResult.moves.length > 0 && (
                <div className="commit-moves">
                  <h4>File Moves</h4>
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Source</th>
                        <th>→ Destination</th>
                      </tr>
                    </thead>
                    <tbody>
                      {commitResult.moves.slice(0, 50).map((m, i) => (
                        <tr key={i}>
                          <td className="path-cell">{m.source}</td>
                          <td className="path-cell">{m.destination}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {commitResult.moves.length > 50 && (
                    <p className="settings-hint">
                      Showing 50 of {commitResult.moves.length} moves.
                    </p>
                  )}
                </div>
              )}
              {commitResult.errors.length > 0 && (
                <div className="error-list">
                  <h4>Errors</h4>
                  <ul>
                    {commitResult.errors.map((e, i) => <li key={i}>{e}</li>)}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* --- File Browser --- */}
      {manifest && manifest.files.length > 0 && (
        <div className="settings-section">
          <h2>Discovered Files ({filteredFiles.length} of {manifest.files.length})</h2>

          {/* Filters */}
          <div className="scan-filters">
            <input
              type="text"
              className="text-input"
              placeholder="Filter by artist, album, title, or path…"
              value={fileFilter}
              onChange={(e) => setFileFilter(e.target.value)}
            />
            <label className="settings-label inline">
              <input
                type="checkbox"
                checked={showOnlyMoves}
                onChange={(e) => setShowOnlyMoves(e.target.checked)}
              />{" "}
              Only files needing move
            </label>
            <label className="settings-label inline">
              <input
                type="checkbox"
                checked={showRawManifest}
                onChange={(e) => setShowRawManifest(e.target.checked)}
              />{" "}
              Raw JSON
            </label>
          </div>

          {showRawManifest ? (
            <pre className="json-preview">
              {JSON.stringify(manifest, null, 2)}
            </pre>
          ) : (
            <div className="scan-files-table-wrap">
              <table className="data-table scan-files-table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Artist</th>
                    <th>Album</th>
                    <th>Title</th>
                    <th>Codec</th>
                    <th>Dur</th>
                    <th>Size</th>
                    <th>Art</th>
                    <th>Move</th>
                    <th>Canonical Path</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredFiles.slice(0, 200).map((f, i) => (
                    <ScannedFileRow key={i} file={f} index={i + 1} formatDuration={formatDuration} formatSize={formatSize} />
                  ))}
                </tbody>
              </table>
              {filteredFiles.length > 200 && (
                <p className="settings-hint">
                  Showing 200 of {filteredFiles.length} files. Use the filter to narrow down.
                </p>
              )}
            </div>
          )}

          {/* File errors */}
          {errorFiles.length > 0 && !showRawManifest && (
            <div className="error-list">
              <h4>Files with Errors ({errorFiles.length})</h4>
              <ul>
                {errorFiles.slice(0, 20).map((f, i) => (
                  <li key={i}>
                    <strong>{f.relative_path}</strong>: {f.errors.join(", ")}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* --- DB Operations --- */}
      <div className="settings-section">
        <h2>Database Operations</h2>
        <p className="settings-hint">
          Rebuild the database index from on-disk metadata sidecars, recover an interrupted
          commit, or roll back the last committed import.
        </p>
        <div className="admin-form">
          <button className="admin-btn" onClick={handleRebuild} disabled={busy}>
            Rebuild DB from Sidecars
          </button>
          <button className="admin-btn" onClick={handleRecover} disabled={busy}>
            Recover Interrupted Commit
          </button>
          <button className="admin-btn danger" onClick={handleRollback} disabled={busy}>
            Rollback Last Commit
          </button>
        </div>
      </div>

      {message && <div className="success">{message}</div>}
      {error && <div className="error">{error}</div>}
    </div>
  );
}

function ScannedFileRow({
  file,
  index,
  formatDuration,
  formatSize,
}: {
  file: ScannedFileEntry;
  index: number;
  formatDuration: (s: number | null) => string;
  formatSize: (b: number) => string;
}) {
  const [expanded, setExpanded] = useState(false);
  return (
    <>
      <tr onClick={() => setExpanded(!expanded)} className="scan-file-row">
        <td>{index}</td>
        <td>{file.metadata.artist || "—"}</td>
        <td>{file.metadata.album || "—"}</td>
        <td>{file.metadata.title || file.relative_path}</td>
        <td>{(file.codec ?? "—").toUpperCase()}</td>
        <td>{formatDuration(file.duration)}</td>
        <td>{formatSize(file.file_size)}</td>
        <td>{file.has_embedded_artwork ? "✓" : ""}</td>
        <td>{file.needs_move ? <span className="move-badge">move</span> : ""}</td>
        <td className="path-cell">{file.canonical_path}</td>
      </tr>
      {expanded && (
        <tr className="scan-file-detail">
          <td colSpan={10}>
            <div className="scan-file-detail-content">
              <div><strong>Source:</strong> {file.relative_path}</div>
              <div><strong>Canonical:</strong> {file.canonical_path}</div>
              <div><strong>Hash:</strong> <code>{file.file_hash.substring(0, 16)}…</code></div>
              <div><strong>Bitrate:</strong> {file.bit_rate ? `${Math.round(file.bit_rate / 1000)} kbps` : "—"}</div>
              <div><strong>Sample Rate:</strong> {file.sample_rate ? `${file.sample_rate} Hz` : "—"}</div>
              <div><strong>Channels:</strong> {file.channels ?? "—"}</div>
              <div><strong>Bit Depth:</strong> {file.bit_depth ?? "—"}</div>
              <div><strong>Track #:</strong> {file.metadata.track_number ?? "—"}</div>
              <div><strong>Year:</strong> {file.metadata.year ?? "—"}</div>
              <div><strong>Genre:</strong> {file.metadata.genre ?? "—"}</div>
              <div><strong>Album Artist:</strong> {file.metadata.album_artist ?? "—"}</div>
              {file.errors.length > 0 && (
                <div className="error"><strong>Errors:</strong> {file.errors.join(", ")}</div>
              )}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

// ---------- Duplicates ----------

function DuplicatesSection() {
  const [groups, setGroups] = useState<DuplicateGroup[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getDuplicates()
      .then(setGroups)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleQuarantine = useCallback(
    (id: string) => {
      setBusyId(id);
      quarantineDuplicate(id)
        .then(() => load())
        .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
        .finally(() => setBusyId(null));
    },
    [load],
  );

  if (loading) return <div className="loading">Loading duplicates…</div>;
  if (error) return <div className="error">{error}</div>;

  return (
    <div>
      <h1>Duplicate Review</h1>
      {groups.length === 0 ? (
        <p className="empty">No duplicate groups found.</p>
      ) : (
        <div className="duplicate-list">
          {groups.map((group) => (
            <div key={group.group_id} className="duplicate-group">
              <div className="duplicate-group-header">
                <strong>Group {group.group_id}</strong>
                {group.fingerprint && (
                  <span className="list-meta">fp: {group.fingerprint}</span>
                )}
                <button
                  className="admin-btn danger"
                  onClick={() => handleQuarantine(group.group_id)}
                  disabled={busyId === group.group_id}
                >
                  {busyId === group.group_id ? "…" : "Quarantine"}
                </button>
              </div>
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Audio File ID</th>
                    <th>Path</th>
                  </tr>
                </thead>
                <tbody>
                  {group.files.map((file) => (
                    <tr key={file.audio_file_id}>
                      <td>{file.audio_file_id}</td>
                      <td>{file.path}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ---------- Merge Albums ----------

function MergeAlbumsSection() {
  const [groups, setGroups] = useState<DuplicateAlbumGroup[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [merging, setMerging] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getDuplicateAlbums()
      .then((data) => setGroups(data))
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleMerge = useCallback(
    (group: DuplicateAlbumGroup, targetId: number) => {
      const sourceIds = group.albums
        .filter((a) => a.album_id !== targetId)
        .map((a) => a.album_id);
      if (sourceIds.length === 0) return;
      const target = group.albums.find((a) => a.album_id === targetId);
      const artistNames = new Set(group.albums.map((a) => a.artist));
      const isCompilation = artistNames.size > 1;
      const albumArtist = isCompilation ? "Various Artists" : undefined;

      const label = `"${group.title}" — merge ${sourceIds.length} album(s) into "${target?.artist ?? "Unknown"} — ${target?.title ?? ""}"${isCompilation ? " (as Various Artists)" : ""}`;
      if (
        !window.confirm(
          `Merge ${label}?\n\nThis will physically move audio files into the target album directory and update the database. This cannot be undone.`,
        )
      )
        return;

      setMerging(label);
      setMessage(null);
      setError(null);
      mergeAlbums(targetId, sourceIds, albumArtist)
        .then((res: MergeAlbumsResponse) => {
          setMessage(
            `Merged ${res.merged_count} album(s), moved ${res.tracks_moved} track(s). ` +
              `Deleted album IDs: ${res.deleted_album_ids.join(", ")}`,
          );
          load();
        })
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setMerging(null));
    },
    [load],
  );

  const handleAutoMergeAll = useCallback(() => {
    if (groups.length === 0) return;
    if (
      !window.confirm(
        `Auto-merge all ${groups.length} duplicate groups?\n\n` +
          `Each group will be merged into the album with the most tracks. ` +
          `Audio files will be physically moved. This cannot be undone.`,
      )
    )
      return;

    setMerging("auto-merge-all");
    setError(null);
    setMessage(null);

    mergeAllDuplicateAlbums()
      .then((res: MergeAllResponse) => {
        setMessage(
          `Merged ${res.groups_merged} groups, moved ${res.total_tracks_moved} tracks, ` +
            `deleted ${res.total_albums_deleted} duplicate albums.`,
        );
        load();
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setMerging(null));
  }, [groups, load]);

  if (loading) return <div className="loading">Finding duplicate albums…</div>;

  return (
    <div className="merge-albums-page">
      <h1>Merge Albums</h1>
      <p className="meta">
        Albums with the same title but appearing as separate entries are grouped
        below. Merging physically moves audio files into the target album
        directory and updates the database. Source albums are deleted.
      </p>

      {error && <div className="error">{error}</div>}
      {message && <div className="success">{message}</div>}

      {groups.length === 0 ? (
        <div className="empty">
          <p>No duplicate album titles found.</p>
          <p className="meta">
            Every album title in your library is unique. Nothing to merge.
          </p>
        </div>
      ) : (
        <>
          <div className="merge-auto-bar">
            <button
              className="admin-btn merge-auto-btn"
              onClick={handleAutoMergeAll}
              disabled={merging !== null}
            >
              {merging === "auto-merge-all"
                ? "Merging all groups…"
                : `Auto-merge all ${groups.length} groups`}
            </button>
            <span className="meta">
              Merges each group into the album with the most tracks.
            </span>
          </div>
          <div className="merge-groups">
            {groups.map((group) => {
              const artistNames = new Set(group.albums.map((a) => a.artist));
              const isCompilation = artistNames.size > 1;
              return (
                <div key={group.title} className="merge-group">
                  <div className="merge-group-header">
                    <h2>{group.title}</h2>
                    <span className="badge badge-info">
                      {group.albums.length} albums
                    </span>
                    {isCompilation && (
                      <span className="badge badge-compilation">
                        Different artists
                      </span>
                    )}
                  </div>
                  <div className="merge-album-list">
                    {group.albums.map((album) => (
                      <div key={album.album_id} className="merge-album-item">
                        <div className="cover-placeholder merge-cover">
                          <img
                            src={artworkCoverUrl(album.album_id, 80)}
                            alt=""
                            className="album-cover-img"
                            loading="lazy"
                            onError={(e) => {
                              (e.currentTarget as HTMLImageElement).style.display = "none";
                            }}
                          />
                        </div>
                        <div className="merge-album-info">
                          <span className="merge-album-title">{album.title}</span>
                          <span className="merge-album-artist">
                            {album.artist ?? "Unknown Artist"}
                            {album.year ? ` · ${album.year}` : ""}
                          </span>
                          <span className="merge-album-tracks">
                            {album.track_count} track{album.track_count !== 1 ? "s" : ""}
                          </span>
                        </div>
                        <button
                          className="admin-btn merge-btn"
                          onClick={() => handleMerge(group, album.album_id)}
                          disabled={merging !== null}
                        >
                          Merge into this
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}

// ---------- Integrity ----------

function IntegritySection() {
  const [report, setReport] = useState<IntegrityReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getIntegrityReport()
      .then(setReport)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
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
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setBusy(false));
  }, [load]);

  if (loading) return <div className="loading">Loading integrity report…</div>;
  if (error) return <div className="error">{error}</div>;

  const mismatches = report?.checksum_mismatches ?? [];
  const missing = report?.missing_files ?? [];

  return (
    <div>
      <h1>Integrity</h1>
      <div className="admin-form">
        <button className="admin-btn" onClick={handleScan} disabled={busy}>
          {busy ? "Running…" : "Run Integrity Scan"}
        </button>
      </div>
      {message && <div className="success">{message}</div>}

      <div className="integrity-report">
        <h3>Checksum Mismatches ({mismatches.length})</h3>
        {mismatches.length === 0 ? (
          <p className="empty">No checksum mismatches.</p>
        ) : (
          <table className="admin-table">
            <tbody>
              {mismatches.map((row, i) => (
                <tr key={i}>
                  <td>
                    <pre className="json-preview">
                      {JSON.stringify(row, null, 2)}
                    </pre>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        <h3>Missing Files ({missing.length})</h3>
        {missing.length === 0 ? (
          <p className="empty">No missing files.</p>
        ) : (
          <table className="admin-table">
            <tbody>
              {missing.map((row, i) => (
                <tr key={i}>
                  <td>
                    <pre className="json-preview">
                      {JSON.stringify(row, null, 2)}
                    </pre>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

// ---------- Users & Devices ----------

function UsersSection() {
  const [users, setUsers] = useState<UserSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<number | null>(null);

  const [newUsername, setNewUsername] = useState("");
  const [newDisplayName, setNewDisplayName] = useState("");
  const [newRole, setNewRole] = useState("member");
  const [creating, setCreating] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getUsers()
      .then(setUsers)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = useCallback(() => {
    if (!newUsername.trim()) return;
    setCreating(true);
    setError(null);
    createUser({
      username: newUsername.trim(),
      display_name: newDisplayName.trim() || undefined,
      role: newRole,
    })
      .then(() => {
        setNewUsername("");
        setNewDisplayName("");
        setNewRole("member");
        load();
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setCreating(false));
  }, [newUsername, newDisplayName, newRole, load]);

  if (loading) return <div className="loading">Loading users…</div>;

  return (
    <div>
      <h1>Users</h1>
      {error && <div className="error">{error}</div>}

      <div className="admin-form">
        <h3>Create User</h3>
        <label className="settings-label">Username</label>
        <input
          type="text"
          className="text-input"
          value={newUsername}
          onChange={(e) => setNewUsername(e.target.value)}
          placeholder="username"
        />
        <label className="settings-label">Display name (optional)</label>
        <input
          type="text"
          className="text-input"
          value={newDisplayName}
          onChange={(e) => setNewDisplayName(e.target.value)}
          placeholder="Display Name"
        />
        <label className="settings-label">Role</label>
        <select
          className="text-input"
          value={newRole}
          onChange={(e) => setNewRole(e.target.value)}
        >
          <option value="member">Member</option>
          <option value="admin">Admin</option>
        </select>
        <button className="admin-btn" onClick={handleCreate} disabled={creating}>
          {creating ? "Creating…" : "Create User"}
        </button>
      </div>

      <PairingCodeSection />

      <h3>Users</h3>
      {users.length === 0 ? (
        <p className="empty">No users.</p>
      ) : (
        <table className="admin-table">
          <thead>
            <tr>
              <th>Username</th>
              <th>Display Name</th>
              <th>Role</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {users.map((user) => (
              <UserRow
                key={user.user_id}
                user={user}
                expanded={expanded === user.user_id}
                onToggle={() =>
                  setExpanded(expanded === user.user_id ? null : user.user_id)
                }
              />
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function UserRow({
  user,
  expanded,
  onToggle,
}: {
  user: UserSummary;
  expanded: boolean;
  onToggle: () => void;
}) {
  return (
    <>
      <tr onClick={onToggle} className="clickable-row">
        <td>{user.username}</td>
        <td>{user.display_name ?? "—"}</td>
        <td>{user.role ?? "—"}</td>
        <td>{expanded ? "▾" : "▸"}</td>
      </tr>
      {expanded && (
        <tr className="expandable-row">
          <td colSpan={4}>
            <DevicesList userId={user.user_id} />
          </td>
        </tr>
      )}
    </>
  );
}

function DevicesList({ userId }: { userId: number }) {
  const [devices, setDevices] = useState<DeviceEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getDevices(userId)
      .then(setDevices)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoading(false));
  }, [userId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleRevoke = useCallback(
    (deviceId: number) => {
      setBusyId(deviceId);
      revokeDevice(deviceId)
        .then(() => load())
        .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
        .finally(() => setBusyId(null));
    },
    [userId, load],
  );

  if (loading) return <div className="loading">Loading devices…</div>;
  if (error) return <div className="error">{error}</div>;

  return (
    <div className="devices-list">
      <h4>Devices</h4>
      {devices.length === 0 ? (
        <p className="empty">No devices.</p>
      ) : (
        <table className="admin-table">
          <thead>
            <tr>
              <th>Device ID</th>
              <th>Name</th>
              <th>Platform</th>
              <th>Active</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {devices.map((device) => (
              <tr key={device.device_id}>
                <td>{device.device_id}</td>
                <td>{device.device_name ?? "—"}</td>
                <td>{device.platform ?? "—"}</td>
                <td>{device.active === false ? "No" : "Yes"}</td>
                <td>
                  <button
                    className="admin-btn danger"
                    onClick={() => handleRevoke(device.device_id)}
                    disabled={busyId === device.device_id}
                  >
                    {busyId === device.device_id ? "…" : "Revoke"}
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

function PairingCodeSection() {
  const [code, setCode] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [role, setRole] = useState("household");
  const [ttlMinutes, setTtlMinutes] = useState(60);

  const handleGenerate = useCallback(() => {
    setBusy(true);
    setError(null);
    setCode(null);
    generatePairingCode(role, ttlMinutes * 60)
      .then((res) => {
        setCode(res.code ?? (res as unknown as { pairing_code?: string }).pairing_code ?? null);
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setBusy(false));
  }, [role, ttlMinutes]);

  const handleCopy = useCallback(() => {
    if (code) {
      navigator.clipboard.writeText(code).catch(() => {});
    }
  }, [code]);

  const ttlOptions = [
    { label: "10 minutes", minutes: 10 },
    { label: "1 hour", minutes: 60 },
    { label: "4 hours", minutes: 240 },
    { label: "24 hours", minutes: 1440 },
    { label: "7 days", minutes: 10080 },
  ];

  const roleOptions = [
    { value: "guest", label: "Guest (browse only)" },
    { value: "household", label: "Household (full access)" },
    { value: "library_manager", label: "Library Manager" },
    { value: "admin", label: "Admin" },
    { value: "child", label: "Child (restricted)" },
  ];

  return (
    <div className="admin-form pairing-code-section">
      <h3>Pairing Code</h3>
      <p className="meta">
        Generate a one-time code for a new device to pair with this TrackHarbor
        server. The user enters this code on the login screen.
      </p>

      <div className="pairing-controls">
        <label className="pairing-field">
          <span className="pairing-label">Role</span>
          <select value={role} onChange={(e) => setRole(e.target.value)} className="admin-select">
            {roleOptions.map((r) => (
              <option key={r.value} value={r.value}>{r.label}</option>
            ))}
          </select>
        </label>

        <label className="pairing-field">
          <span className="pairing-label">Valid for</span>
          <select
            value={ttlMinutes}
            onChange={(e) => setTtlMinutes(Number(e.target.value))}
            className="admin-select"
          >
            {ttlOptions.map((t) => (
              <option key={t.minutes} value={t.minutes}>{t.label}</option>
            ))}
          </select>
        </label>

        <button className="admin-btn" onClick={handleGenerate} disabled={busy}>
          {busy ? "Generating…" : "Generate Code"}
        </button>
      </div>

      {code && (
        <div className="pairing-result">
          <div className="pairing-code-display">
            <span className="pairing-code-value">{code}</span>
            <button className="admin-btn small" onClick={handleCopy} title="Copy to clipboard">
              Copy
            </button>
          </div>
          <p className="meta">
            Expires in {ttlOptions.find((t) => t.minutes === ttlMinutes)?.label ?? `${ttlMinutes} minutes`}.
            One-time use only.
          </p>
        </div>
      )}
      {error && <div className="error">{error}</div>}
    </div>
  );
}

// ---------- Connectivity ----------

function ConnectivitySection() {
  const [providers, setProviders] = useState<ConnectivityProvider[]>([]);
  const [routeHints, setRouteHints] = useState<RouteHint[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyName, setBusyName] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([getConnectivityStatus(), getRouteHints()])
      .then(([status, hints]) => {
        setProviders(status.providers ?? []);
        setRouteHints(hints);
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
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
        .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
        .finally(() => setBusyName(null));
    },
    [load],
  );

  if (loading) return <div className="loading">Loading connectivity…</div>;
  if (error) return <div className="error">{error}</div>;

  return (
    <div>
      <h1>Connectivity</h1>
      {providers.length === 0 ? (
        <p className="empty">No connectivity providers.</p>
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
                  <span className="tag accent">{provider.enabled ? "Enabled" : "Disabled"}</span>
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

      <h3>Route Hints</h3>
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
                <td style={{ fontFamily: "monospace", fontSize: "0.8125rem" }}>{hint.hint}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

// ---------- Ripping ----------

function RippingSection() {
  const [drives, setDrives] = useState<RipDrive[]>([]);
  const [jobs, setJobs] = useState<RipJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    Promise.all([getDrives(), getRipJobs()])
      .then(([d, j]) => {
        setDrives(d);
        setJobs(j);
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="loading">Loading ripping…</div>;
  if (error) return <div className="error">{error}</div>;

  return (
    <div>
      <h1>CD Ripping</h1>
      <h3>Drives</h3>
      {drives.length === 0 ? (
        <p className="empty">No drives detected.</p>
      ) : (
        <table className="admin-table">
          <thead>
            <tr>
              <th>Drive ID</th>
              <th>Name</th>
            </tr>
          </thead>
          <tbody>
            {drives.map((drive) => (
              <tr key={drive.drive_id}>
                <td>{drive.drive_id}</td>
                <td>{drive.name ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h3>Jobs</h3>
      {jobs.length === 0 ? (
        <p className="empty">No rip jobs.</p>
      ) : (
        <table className="admin-table">
          <thead>
            <tr>
              <th>Job ID</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {jobs.map((job, idx) => (
              <tr key={job.job_id ?? idx}>
                <td>{job.job_id}</td>
                <td>{job.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

// ---------- Backup ----------

function BackupSection() {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleBackup = useCallback(() => {
    setBusy(true);
    setError(null);
    setMessage(null);
    createBackup()
      .then(() => setMessage("Backup created."))
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setBusy(false));
  }, []);

  return (
    <div>
      <h1>Backup & Restore</h1>
      <div className="admin-form">
        <button className="admin-btn" onClick={handleBackup} disabled={busy}>
          {busy ? "Creating…" : "Create Backup"}
        </button>
      </div>
      {message && <div className="success">{message}</div>}
      {error && <div className="error">{error}</div>}
    </div>
  );
}

// ---------- Devices (all) ----------

function DevicesSection() {
  const [devices, setDevices] = useState<DeviceEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getDevices()
      .then(setDevices)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleRevoke = useCallback(
    (deviceId: number) => {
      setBusyId(deviceId);
      revokeDevice(deviceId)
        .then(() => load())
        .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
        .finally(() => setBusyId(null));
    },
    [load],
  );

  if (loading) return <div className="loading">Loading devices…</div>;
  if (error) return <div className="error">{error}</div>;

  return (
    <div>
      <h1>Devices</h1>
      <p className="meta">All paired devices across all users.</p>
      {devices.length === 0 ? (
        <p className="empty">No devices paired yet. Generate a pairing code in the Users section.</p>
      ) : (
        <table className="admin-table">
          <thead>
            <tr>
              <th>Device ID</th>
              <th>Name</th>
              <th>Platform</th>
              <th>Active</th>
              <th>Last Seen</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {devices.map((device) => (
              <tr key={device.device_id}>
                <td>{device.device_id}</td>
                <td>{device.device_name ?? "—"}</td>
                <td>{device.platform ?? "—"}</td>
                <td>
                  <span className={`tag${device.active === false ? "" : " accent"}`}>
                    {device.active === false ? "Revoked" : "Active"}
                  </span>
                </td>
                <td>{device.last_seen ?? "—"}</td>
                <td>
                  {device.active !== false && (
                    <button
                      className="admin-btn danger"
                      onClick={() => handleRevoke(device.device_id)}
                      disabled={busyId === device.device_id}
                    >
                      {busyId === device.device_id ? "…" : "Revoke"}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

// ---------- Setup (first-run) ----------

function SetupSection() {
  const [health, setHealth] = useState<Record<string, unknown> | null>(null);
  const [caps, setCaps] = useState<ServerCapabilities | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.allSettled([getHealth(), getCapabilities()])
      .then(([h, c]) => {
        if (h.status === "fulfilled") setHealth(h.value as unknown as Record<string, unknown>);
        if (c.status === "fulfilled") setCaps(c.value);
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="loading">Loading setup status…</div>;

  const serverId = health?.server_id ?? "—";
  const version = health?.version ?? "—";
  const status = health?.status ?? "—";

  return (
    <div>
      <h1>Setup</h1>
      <p className="meta">
        First-run configuration status. Use this checklist to verify your server
        is ready to import and serve music.
      </p>

      <h3>Server Status</h3>
      <div className="health-status">
        <div className="health-row">
          <span className="health-key">Status</span>
          <span className="health-value">{String(status)}</span>
        </div>
        <div className="health-row">
          <span className="health-key">Server ID</span>
          <span className="health-value">{String(serverId)}</span>
        </div>
        <div className="health-row">
          <span className="health-key">Version</span>
          <span className="health-value">{String(version)}</span>
        </div>
      </div>

      <h3>Setup Checklist</h3>
      <div className="setup-checklist">
        <SetupStep
          done={status === "ok"}
          label="Server is running"
          detail="The TrackHarbor server process is up and responding to health checks."
        />
        <SetupStep
          done={Boolean(serverId && serverId !== "—")}
          label="Server identity generated"
          detail="A stable server ID is assigned. This is used for federation and device pairing."
        />
        <SetupStep
          done={false}
          label="Music root configured"
          detail="Set a TrackHarbor-managed directory where imported music will be copied. Use the Import section to start scanning."
          actionLabel="Go to Import"
          onAction={() => { window.location.hash = "import"; }}
        />
        <SetupStep
          done={false}
          label="Import your collection"
          detail="Scan an external folder and commit the import to copy files into the managed library."
          actionLabel="Go to Import"
          onAction={() => { window.location.hash = "import"; }}
        />
        <SetupStep
          done={Boolean(caps && caps.capabilities.some((c) => c.name === "streaming" && c.enabled))}
          label="Streaming enabled"
          detail="Stream original-quality audio on your LAN and transcoded Opus remotely."
        />
        <SetupStep
          done={false}
          label="Create family users"
          detail="Generate pairing codes for family members to pair their devices."
          actionLabel="Go to Users"
          onAction={() => { window.location.hash = "users"; }}
        />
        <SetupStep
          done={false}
          label="Back up your database"
          detail="Create a backup of the database and configuration after initial setup."
          actionLabel="Go to Backup"
          onAction={() => { window.location.hash = "backup"; }}
        />
      </div>

      <h3>Capabilities</h3>
      {caps && (
        <div className="capability-tags" style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
          {caps.capabilities.map((cap) => (
            <span
              key={cap.name}
              className={`capability-badge${cap.enabled ? " enabled" : ""}`}
            >
              {cap.name} {cap.version ? `v${cap.version}` : ""}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

function SetupStep({
  done,
  label,
  detail,
  actionLabel,
  onAction,
}: {
  done: boolean;
  label: string;
  detail: string;
  actionLabel?: string;
  onAction?: () => void;
}) {
  return (
    <div className="setup-step">
      <span className={`setup-step-icon${done ? " done" : ""}`}>
        {done ? "✓" : "○"}
      </span>
      <div className="setup-step-content">
        <div className="setup-step-label">{label}</div>
        <div className="setup-step-detail">{detail}</div>
        {actionLabel && onAction && (
          <button className="admin-btn" onClick={onAction} style={{ marginTop: "0.5rem" }}>
            {actionLabel}
          </button>
        )}
      </div>
    </div>
  );
}
