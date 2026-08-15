import { useSkin, type SkinPreset } from "../context/SkinContext";
import { useAuth } from "../context/AuthContext";

const SKIN_PRESETS: { id: SkinPreset; label: string }[] = [
  { id: "steel", label: "Steel" },
  { id: "midnight", label: "Midnight" },
  { id: "paper", label: "Paper" },
  { id: "neon", label: "Neon" },
  { id: "nightwave", label: "Nightwave" },
];

export default function SettingsPage() {
  const { skin, setSkin } = useSkin();
  const { logout, serverUrl } = useAuth();

  return (
    <div className="page">
      <h1>Profile</h1>
      <section className="settings-section">
        <h2>Server</h2>
        <label className="settings-label">Server URL</label>
        <input
          type="text"
          value={serverUrl}
          readOnly
          className="text-input"
        />
      </section>

      <section className="settings-section">
        <h2>Appearance</h2>
        <label className="settings-label">Skin preset</label>
        <div className="skin-selector">
          {SKIN_PRESETS.map((preset) => (
            <button
              key={preset.id}
              className={`skin-preset-btn${skin === preset.id ? " active" : ""}`}
              onClick={() => setSkin(preset.id)}
            >
              {preset.label}
            </button>
          ))}
        </div>
        <p className="meta" style={{ marginTop: "0.75rem", fontSize: "0.8125rem" }}>
          Skins recolor the entire app live — every component reads from the same token set.
        </p>
      </section>

      <section className="settings-section">
        <h2>Account</h2>
        <button onClick={logout} className="admin-btn danger">Sign Out</button>
      </section>
    </div>
  );
}
