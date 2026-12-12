import React, { useEffect, useState } from "react";
import { Database, Key, Save, Shield } from "lucide-react";
import { api } from "../services/api";

export const SettingsPage: React.FC = () => {
  const [cfg, setCfg] = useState<any>(null);
  const [clientId, setClientId] = useState("");
  const [clientSecret, setClientSecret] = useState("");
  const [redirectUri, setRedirectUri] = useState("http://127.0.0.1:8000/api/accounts/oauth/callback");
  const [newAuthPassword, setNewAuthPassword] = useState("");
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    try {
      const [sRes, aRes] = await Promise.all([
        api.get<any>("/api/settings"),
        api.get<{ logs: any[] }>("/api/settings/audit-logs"),
      ]);
      setCfg(sRes);
      if (sRes.google_redirect_uri) setRedirectUri(sRes.google_redirect_uri);
      setAuditLogs(aRes.logs);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const saveGoogleOAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await api.post("/api/settings/google-oauth", {
        client_id: clientId,
        client_secret: clientSecret,
        redirect_uri: redirectUri,
      });
      setClientSecret("");
      setMsg("Saved Google OAuth Client credentials securely.");
      await load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const saveGeneral = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cfg) return;
    await api.put("/api/settings", {
      default_timezone: cfg.default_timezone,
      dry_run_mode: cfg.dry_run_mode,
      desktop_notifications_enabled: cfg.desktop_notifications_enabled,
      studio_auth_enabled: cfg.studio_auth_enabled,
      studio_auth_password: newAuthPassword || undefined,
      max_concurrent_uploads: cfg.throttling.max_concurrent_uploads,
      upload_delay_seconds: cfg.throttling.upload_delay_seconds,
      max_uploads_per_hour: cfg.throttling.max_uploads_per_hour,
      default_daily_upload_limit: cfg.throttling.default_daily_upload_limit,
    });
    setNewAuthPassword("");
    setMsg("Settings saved.");
    await load();
  };

  const createBackup = async () => {
    const res = await api.post<any>("/api/settings/backup");
    setMsg(res.ok ? `Database backup created at ${res.backup_path}` : res.message);
  };

  if (!cfg) return <div className="text-slate-400">Loading settings...</div>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Settings & Security</h1>
        <p className="text-sm text-slate-400">
          Configure Google Cloud OAuth credentials, upload throttling, local dashboard authentication, and database backups.
        </p>
      </div>

      {msg && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-200">{msg}</div>}
      {err && <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">{err}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form onSubmit={saveGoogleOAuth} className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <div className="text-sm font-semibold text-white flex items-center gap-2">
            <Key className="h-4 w-4 text-sky-400" /> Google Cloud OAuth 2.0 Credentials
          </div>
          <p className="text-xs text-slate-400">
            Status: {cfg.google_oauth_configured ? `Configured (${cfg.google_client_id})` : "Not configured yet"}
          </p>
          <input
            type="text"
            required
            value={clientId}
            onChange={(e) => setClientId(e.target.value)}
            placeholder="Google OAuth Client ID"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
          />
          <input
            type="password"
            required
            value={clientSecret}
            onChange={(e) => setClientSecret(e.target.value)}
            placeholder="Google OAuth Client Secret"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
          />
          <input
            type="text"
            value={redirectUri}
            onChange={(e) => setRedirectUri(e.target.value)}
            placeholder="Redirect URI"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
          />
          <button type="submit" className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white">
            Save OAuth Credentials
          </button>
        </form>

        <form onSubmit={saveGeneral} className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <div className="text-sm font-semibold text-white flex items-center gap-2">
            <Shield className="h-4 w-4 text-emerald-400" /> Studio & Upload Throttling
          </div>
          <div className="grid grid-cols-2 gap-3 text-xs">
            <div>
              <label className="text-slate-400">Default Timezone</label>
              <input
                type="text"
                value={cfg.default_timezone}
                onChange={(e) => setCfg({ ...cfg, default_timezone: e.target.value })}
                className="w-full mt-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
              />
            </div>
            <div>
              <label className="text-slate-400">Max Concurrent Uploads</label>
              <input
                type="number"
                value={cfg.throttling.max_concurrent_uploads}
                onChange={(e) => setCfg({ ...cfg, throttling: { ...cfg.throttling, max_concurrent_uploads: Number(e.target.value) } })}
                className="w-full mt-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
              />
            </div>
            <div>
              <label className="text-slate-400">Delay Between Uploads (sec)</label>
              <input
                type="number"
                value={cfg.throttling.upload_delay_seconds}
                onChange={(e) => setCfg({ ...cfg, throttling: { ...cfg.throttling, upload_delay_seconds: Number(e.target.value) } })}
                className="w-full mt-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
              />
            </div>
            <div>
              <label className="text-slate-400">Max Uploads / Hour</label>
              <input
                type="number"
                value={cfg.throttling.max_uploads_per_hour}
                onChange={(e) => setCfg({ ...cfg, throttling: { ...cfg.throttling, max_uploads_per_hour: Number(e.target.value) } })}
                className="w-full mt-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
              />
            </div>
          </div>

          <div className="space-y-1.5 text-xs text-slate-200">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={cfg.dry_run_mode}
                onChange={(e) => setCfg({ ...cfg, dry_run_mode: e.target.checked })}
              />
              Default to Safe Dry-Run Mode
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={cfg.desktop_notifications_enabled}
                onChange={(e) => setCfg({ ...cfg, desktop_notifications_enabled: e.target.checked })}
              />
              Enable Windows Desktop Notifications
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={cfg.studio_auth_enabled}
                onChange={(e) => setCfg({ ...cfg, studio_auth_enabled: e.target.checked })}
              />
              Require Local Dashboard Login Password
            </label>
          </div>
          {cfg.studio_auth_enabled && (
            <input
              type="password"
              value={newAuthPassword}
              onChange={(e) => setNewAuthPassword(e.target.value)}
              placeholder="Set/change local dashboard password..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-200"
            />
          )}

          <div className="flex gap-2">
            <button type="submit" className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-semibold text-white">
              <Save className="h-3.5 w-3.5" /> Save Settings
            </button>
            <button
              type="button"
              onClick={createBackup}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-700 hover:bg-slate-800 text-xs text-slate-200"
            >
              <Database className="h-3.5 w-3.5" /> Backup Database
            </button>
          </div>
        </form>
      </div>

      {/* Audit Logs */}
      <div className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
        <h2 className="text-sm font-semibold text-white">Security & Action Audit Logs</h2>
        <div className="max-h-60 overflow-y-auto text-xs space-y-1.5">
          {auditLogs.map((l) => (
            <div key={l.id} className="flex justify-between border-b border-slate-800/70 pb-1.5 text-slate-300">
              <span>
                <strong className="text-indigo-300">{l.action}</strong> ({l.entity_type || "system"})
              </span>
              <span className="text-slate-500">{l.created_at}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
