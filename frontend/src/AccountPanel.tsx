import React, { useEffect, useState } from "react";
import { UserCheck, KeyRound, Building2, Plus } from "lucide-react";

export function AccountPanel({
  apiBase,
  token,
  role,
  onClose,
}: {
  apiBase: string;
  token: string;
  role: string;
  onClose: () => void;
}) {
  const [profile, setProfile] = useState<any>();
  const [users, setUsers] = useState<any[]>([]);
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [newUser, setNewUser] = useState({
    name: "",
    email: "",
    password: "",
    role: "truck_owner",
    phone: "",
  });
  const [msg, setMsg] = useState("");

  const load = async () => {
    try {
      const r = await fetch(`${apiBase}/api/v1/org/me`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (r.ok) setProfile(await r.json());
      if (["admin", "fleet_manager"].includes(role)) {
        const ur = await fetch(`${apiBase}/api/v1/org/users`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (ur.ok) setUsers(await ur.json());
      }
    } catch {
      setMsg("Unable to load account details.");
    }
  };

  useEffect(() => {
    if (token) load();
  }, [token, role]);

  const changePassword = async () => {
    setMsg("");
    try {
      const r = await fetch(`${apiBase}/api/v1/auth/change-password`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(pw),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || "Password change failed");
      setPw({ current_password: "", new_password: "" });
      setMsg("Password updated. Existing refresh sessions were revoked.");
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  const addOrgUser = async () => {
    setMsg("");
    try {
      const r = await fetch(`${apiBase}/api/v1/org/users`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(newUser),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || "User creation failed");
      setNewUser({
        name: "",
        email: "",
        password: "",
        role: "truck_owner",
        phone: "",
      });
      setMsg("Organization user created.");
      await load();
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  const toggleActive = async (id: string, active: boolean) => {
    try {
      const r = await fetch(`${apiBase}/api/v1/org/users/${id}`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ active }),
      });
      if (!r.ok) {
        const d = await r.json().catch(() => ({}));
        throw new Error(d.detail || "Update failed");
      }
      await load();
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  return (
    <section className="panel wide">
      <div className="panel-head">
        <div>
          <p className="eyebrow">ACCOUNT & ORGANIZATION</p>
          <h3>Account profile & security</h3>
        </div>
        <button className="mini" onClick={onClose}>
          Close
        </button>
      </div>
      {profile && (
        <div className="result-grid">
          <div className="result">
            <span>Signed in as</span>
            <b>{profile.name}</b>
          </div>
          <div className="result">
            <span>Role & email</span>
            <b>
              {profile.role} · {profile.email}
            </b>
          </div>
          <div className="result">
            <span>Organization</span>
            <b>
              <Building2 size={14} />{" "}
              {profile.organization
                ? `${profile.organization.name} (${profile.organization.org_type})`
                : "Individual / Global"}
            </b>
          </div>
        </div>
      )}
      <div className="form-grid">
        <label>
          Current password
          <input
            type="password"
            value={pw.current_password}
            onChange={(e) => setPw({ ...pw, current_password: e.target.value })}
          />
        </label>
        <label>
          New password (min 8 chars)
          <input
            type="password"
            value={pw.new_password}
            onChange={(e) => setPw({ ...pw, new_password: e.target.value })}
          />
        </label>
      </div>
      <button onClick={changePassword}>
        <KeyRound size={15} /> Change password
      </button>

      {["admin", "fleet_manager"].includes(role) && (
        <div style={{ marginTop: 22 }}>
          <h4>Organization users & staff provisioning</h4>
          <div className="form-grid">
            <label>
              Name
              <input
                value={newUser.name}
                onChange={(e) => setNewUser({ ...newUser, name: e.target.value })}
              />
            </label>
            <label>
              Email
              <input
                value={newUser.email}
                onChange={(e) => setNewUser({ ...newUser, email: e.target.value })}
              />
            </label>
            <label>
              Temporary password
              <input
                type="password"
                value={newUser.password}
                onChange={(e) =>
                  setNewUser({ ...newUser, password: e.target.value })
                }
              />
            </label>
            <label>
              Role
              <select
                value={newUser.role}
                onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}
              >
                <option value="truck_owner">truck_owner</option>
                <option value="fleet_manager">fleet_manager</option>
                <option value="shipper">shipper</option>
                {role === "admin" && <option value="admin">admin</option>}
              </select>
            </label>
            <label>
              Phone (optional)
              <input
                value={newUser.phone}
                onChange={(e) => setNewUser({ ...newUser, phone: e.target.value })}
              />
            </label>
          </div>
          <button onClick={addOrgUser}>
            <Plus size={15} /> Provision user
          </button>
          {users.map((u) => (
            <div className="record" key={u.id}>
              <UserCheck size={15} />
              <span>
                <b>
                  {u.name} · {u.role}
                </b>
                <small>
                  {u.email} · {u.active ? "active" : "deactivated"}
                </small>
              </span>
              {u.id !== profile?.id && (
                <button
                  className={u.active ? "mini danger" : "mini"}
                  onClick={() => toggleActive(u.id, !u.active)}
                >
                  {u.active ? "Deactivate" : "Reactivate"}
                </button>
              )}
            </div>
          ))}
        </div>
      )}
      {msg && <div className="workflow-message">{msg}</div>}
    </section>
  );
}
