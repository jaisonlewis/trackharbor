/**
 * RippingPage — CD ripping UI.
 *
 * Lists optical drives, scans a disc for release candidates, starts a rip,
 * and lists rip jobs with progress and pause/retry controls.
 */
import { useCallback, useEffect, useState } from "react";
import {
  getDrives,
  getRipJob,
  getRipJobs,
  pauseRipJob,
  retryRipJob,
  scanDisc,
  startRip,
} from "../api";
import type {
  DiscRelease,
  DiscScanResult,
  RipDrive,
  RipJob,
  RipJobDetail,
} from "../api/types";

export default function RippingPage() {
  const [drives, setDrives] = useState<RipDrive[]>([]);
  const [jobs, setJobs] = useState<RipJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const [selectedDrive, setSelectedDrive] = useState<string>("");
  const [scanning, setScanning] = useState(false);
  const [scanResult, setScanResult] = useState<DiscScanResult | null>(null);
  const [selectedRelease, setSelectedRelease] = useState<string>("");
  const [outputDir, setOutputDir] = useState("");
  const [starting, setStarting] = useState(false);

  const [jobDetails, setJobDetails] = useState<Record<string, RipJobDetail>>({});
  const [busyJobId, setBusyJobId] = useState<number | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([getDrives(), getRipJobs()])
      .then(([d, j]) => {
        setDrives(d);
        setJobs(j);
        if (!selectedDrive && d.length > 0) setSelectedDrive(d[0].drive_id);
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setLoading(false));
  }, [selectedDrive]);

  useEffect(() => {
    load();
  }, [load]);

  // Poll for job progress while any job is active.
  useEffect(() => {
    const hasActive = jobs.some(
      (j) =>
        j.status === "running" ||
        j.status === "pending" ||
        j.status === "queued",
    );
    if (!hasActive) return;
    const interval = setInterval(() => {
      getRipJobs().then(setJobs).catch(() => {});
    }, 2000);
    return () => clearInterval(interval);
  }, [jobs]);

  // Load details for any job lacking progress info.
  useEffect(() => {
    jobs.forEach((job) => {
      if (job.progress == null && job.job_id && !jobDetails[job.job_id]) {
        getRipJob(job.job_id)
          .then((detail) =>
            setJobDetails((prev) => ({ ...prev, [job.job_id]: detail })),
          )
          .catch(() => {});
      }
    });
  }, [jobs, jobDetails]);

  const handleScan = useCallback(() => {
    if (!selectedDrive) return;
    setScanning(true);
    setError(null);
    setMessage(null);
    setScanResult(null);
    setSelectedRelease("");
    scanDisc(selectedDrive)
      .then((res) => {
        setScanResult(res);
        if (res.releases.length > 0) setSelectedRelease(res.releases[0].id);
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setScanning(false));
  }, [selectedDrive]);

  const handleStartRip = useCallback(() => {
    if (!selectedDrive) return;
    setStarting(true);
    setError(null);
    setMessage(null);
    startRip(selectedDrive, outputDir.trim(), selectedRelease || undefined)
      .then((res) => {
        setMessage(`Rip started — job ${res.job_id}.`);
        load();
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setStarting(false));
  }, [selectedDrive, outputDir, selectedRelease, load]);

  const handlePause = useCallback((jobId: number) => {
    setBusyJobId(jobId);
    pauseRipJob(jobId)
      .then(() => load())
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setBusyJobId(null));
  }, [load]);

  const handleRetry = useCallback((jobId: number) => {
    setBusyJobId(jobId);
    retryRipJob(jobId)
      .then(() => load())
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setBusyJobId(null));
  }, [load]);

  if (loading) return <div className="loading">Loading ripping…</div>;

  return (
    <div className="page">
      <h1>CD Ripping</h1>
      {error && <div className="error">{error}</div>}
      {message && <div className="success">{message}</div>}

      <section className="settings-section">
        <h2>Optical Drives</h2>
        {drives.length === 0 ? (
          <p className="empty">No optical drives detected.</p>
        ) : (
          <table className="admin-table">
            <thead>
              <tr>
                <th></th>
                <th>Drive ID</th>
                <th>Name</th>
              </tr>
            </thead>
            <tbody>
              {drives.map((drive) => (
                <tr key={drive.drive_id}>
                  <td>
                    <input
                      type="radio"
                      name="drive"
                      checked={selectedDrive === drive.drive_id}
                      onChange={() => setSelectedDrive(drive.drive_id)}
                    />
                  </td>
                  <td>{drive.drive_id}</td>
                  <td>{drive.name ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <div className="admin-form">
          <button
            className="admin-btn"
            onClick={handleScan}
            disabled={!selectedDrive || scanning}
          >
            {scanning ? "Scanning…" : "Scan Disc"}
          </button>
        </div>
      </section>

      {scanResult && (
        <section className="settings-section">
          <h2>Scan Result</h2>
          <div className="scan-detail-grid">
            <div className="scan-detail-cell">
              <span className="scan-detail-label">Disc ID</span>
              <span className="scan-detail-value">{scanResult.disc_id}</span>
            </div>
            <div className="scan-detail-cell">
              <span className="scan-detail-label">Tracks</span>
              <span className="scan-detail-value">{scanResult.track_count}</span>
            </div>
          </div>

          <h3>Release Candidates</h3>
          {scanResult.releases.length === 0 ? (
            <p className="empty">No matching releases found.</p>
          ) : (
            <table className="admin-table">
              <thead>
                <tr>
                  <th></th>
                  <th>Title</th>
                  <th>Date</th>
                  <th>Country</th>
                </tr>
              </thead>
              <tbody>
                {scanResult.releases.map((release: DiscRelease) => (
                  <tr key={release.id}>
                    <td>
                      <input
                        type="radio"
                        name="release"
                        checked={selectedRelease === release.id}
                        onChange={() => setSelectedRelease(release.id)}
                      />
                    </td>
                    <td>{release.title}</td>
                    <td>{release.date ?? "—"}</td>
                    <td>{release.country ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          <div className="admin-form">
            <label className="settings-label">Output directory (optional)</label>
            <input
              type="text"
              className="text-input"
              value={outputDir}
              onChange={(e) => setOutputDir(e.target.value)}
              placeholder="Leave blank for default library location"
            />
            <button
              className="admin-btn"
              onClick={handleStartRip}
              disabled={starting || !selectedDrive}
            >
              {starting ? "Starting…" : "Start Rip"}
            </button>
          </div>
        </section>
      )}

      <section className="settings-section">
        <h2>Rip Jobs</h2>
        {jobs.length === 0 ? (
          <p className="empty">No rip jobs yet.</p>
        ) : (
          <table className="admin-table">
            <thead>
              <tr>
                <th>Job ID</th>
                <th>Status</th>
                <th>Progress</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((job) => {
                const detail = jobDetails[job.job_id];
                const rawProgress = job.progress ?? detail?.progress ?? null;
                const progress =
                  typeof rawProgress === "number" ? rawProgress : null;
                const isActive = job.status === "running" || job.status === "pending";
                return (
                  <tr key={job.job_id}>
                    <td>{job.job_id}</td>
                    <td>
                      <span className={`tag${isActive ? " accent" : ""}`}>
                        {job.status ?? "—"}
                      </span>
                    </td>
                    <td>
                      {progress != null ? `${Math.round(progress)}%` : "—"}
                    </td>
                    <td>
                      {isActive && (
                        <button
                          className="admin-btn"
                          onClick={() => handlePause(job.job_id)}
                          disabled={busyJobId === job.job_id}
                        >
                          {busyJobId === job.job_id ? "…" : "Pause"}
                        </button>
                      )}
                      {(job.status === "failed" || job.status === "paused") && (
                        <button
                          className="admin-btn"
                          onClick={() => handleRetry(job.job_id)}
                          disabled={busyJobId === job.job_id}
                        >
                          {busyJobId === job.job_id ? "…" : "Retry"}
                        </button>
                      )}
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
