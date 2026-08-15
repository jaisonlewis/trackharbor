/**
 * UsersPage — user management.
 *
 * Lists users with role badges, a create-user form, and per-user device
 * lists with revoke buttons.
 */
import { useCallback, useEffect, useState } from "react";
import { createUser, getDevices, getUsers, revokeDevice } from "../api";
import type { DeviceEntry, UserSummary } from "../api/types";

export default function UsersPage() {
  const [users, setUsers] = useState<UserSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<number | null>(null);

  const [newUsername, setNewUsername] = useState("");
  const [newDisplayName, setNewDisplayName] = useState("");
  const [newRole, setNewRole] = useState("member");
  const [newPassword, setNewPassword] = useState("");
  const [creating, setCreating] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getUsers()
      .then(setUsers)
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      if (!newUsername.trim()) return;
      setCreating(true);
      setError(null);
      createUser({
        username: newUsername.trim(),
        display_name: newDisplayName.trim() || undefined,
        role: newRole,
        password: newPassword || undefined,
      })
        .then(() => {
          setNewUsername("");
          setNewDisplayName("");
          setNewRole("member");
          setNewPassword("");
          load();
        })
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setCreating(false));
    },
    [newUsername, newDisplayName, newRole, newPassword, load],
  );

  if (loading) return <div className="loading">Loading users…</div>;

  return (
    <div className="page">
      <h1>Users</h1>
      {error && <div className="error">{error}</div>}

      <section className="settings-section">
        <h2>Create User</h2>
        <form className="admin-form" onSubmit={handleCreate}>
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
          <label className="settings-label">Password</label>
          <input
            type="password"
            className="text-input"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            placeholder="Password"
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
          <button className="admin-btn" type="submit" disabled={creating}>
            {creating ? "Creating…" : "Create User"}
          </button>
        </form>
      </section>

      <section className="settings-section">
        <h2>Users</h2>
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
      </section>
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
        <td>
          <span className={`tag${user.role === "admin" ? " accent" : ""}`}>
            {user.role ?? "—"}
          </span>
        </td>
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
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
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
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setBusyId(null));
    },
    [load],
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
                <td>
                  <span className={`tag${device.active === false ? "" : " accent"}`}>
                    {device.active === false ? "Revoked" : "Active"}
                  </span>
                </td>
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
