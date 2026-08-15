/**
 * PlaybackSettingsPage — playback profile settings.
 *
 * Edits the current user's playback profile (local, remote_wifi,
 * remote_mobile, remote_high) and lists available transcode profiles.
 */
import { useCallback, useEffect, useState } from "react";
import { getPlaybackProfile, getStreamProfiles, updatePlaybackProfile } from "../api";
import type { PlaybackProfile, TranscodeProfile } from "../api/types";

const FIELDS: { key: keyof PlaybackProfile; label: string; hint: string }[] = [
  { key: "local", label: "Local", hint: "Profile used on the local network." },
  { key: "remote_wifi", label: "Remote (Wi-Fi)", hint: "Profile used over remote Wi-Fi." },
  { key: "remote_mobile", label: "Remote (Mobile)", hint: "Profile used over mobile data." },
  { key: "remote_high", label: "Remote (High)", hint: "High-quality remote profile." },
];

export default function PlaybackSettingsPage() {
  const [profiles, setProfiles] = useState<TranscodeProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const [form, setForm] = useState<PlaybackProfile>({});

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([getPlaybackProfile(), getStreamProfiles()])
      .then(([p, list]) => {
        setForm({
          local: p.local ?? "",
          remote_wifi: p.remote_wifi ?? "",
          remote_mobile: p.remote_mobile ?? "",
          remote_high: p.remote_high ?? "",
        });
        setProfiles(list);
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleSave = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      setSaving(true);
      setError(null);
      setMessage(null);
      updatePlaybackProfile(form)
        .then(() => {
          setMessage("Playback profile saved.");
        })
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setSaving(false));
    },
    [form],
  );

  if (loading) return <div className="loading">Loading playback settings…</div>;

  return (
    <div className="page">
      <h1>Playback Settings</h1>
      {error && <div className="error">{error}</div>}
      {message && <div className="success">{message}</div>}

      <section className="settings-section">
        <h2>Playback Profile</h2>
        <p className="settings-hint">
          Choose which transcode profile is used for each network condition.
        </p>
        <form className="admin-form" onSubmit={handleSave}>
          {FIELDS.map((field) => (
            <div key={field.key}>
              <label className="settings-label">{field.label}</label>
              <select
                className="text-input"
                value={(form[field.key] as string) ?? ""}
                onChange={(e) =>
                  setForm((prev) => ({ ...prev, [field.key]: e.target.value }))
                }
              >
                <option value="">(default)</option>
                {profiles.map((p) => (
                  <option key={p.name} value={p.name}>
                    {p.name} — {p.description}
                  </option>
                ))}
              </select>
              <p className="settings-hint">{field.hint}</p>
            </div>
          ))}
          <button className="admin-btn" type="submit" disabled={saving}>
            {saving ? "Saving…" : "Save Profile"}
          </button>
        </form>
      </section>

      <section className="settings-section">
        <h2>Available Transcode Profiles</h2>
        {profiles.length === 0 ? (
          <p className="empty">No transcode profiles available.</p>
        ) : (
          <table className="admin-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Codec</th>
                <th>Container</th>
                <th>Bitrate</th>
                <th>Description</th>
              </tr>
            </thead>
            <tbody>
              {profiles.map((p) => (
                <tr key={p.name}>
                  <td>{p.name}</td>
                  <td>{p.codec}</td>
                  <td>{p.container}</td>
                  <td>{p.bitrate}</td>
                  <td>{p.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
