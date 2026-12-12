import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ExternalLink, Link2, RefreshCw, ShieldAlert, Trash2, UserPlus } from "lucide-react";
import { api, formatInTimezone } from "../services/api";
import { YouTubeAccount } from "../types/studio";
import { StatusBadge } from "../components/StatusBadge";

export const AccountsPage: React.FC = () => {
  const [accounts, setAccounts] = useState<YouTubeAccount[]>([]);
  const [oauthConfigured, setOauthConfigured] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [searchParams] = useSearchParams();

  const load = async () => {
    try {
      const res = await api.get<{ oauth_configured: boolean; accounts: YouTubeAccount[] }>("/api/accounts");
      setAccounts(res.accounts);
      setOauthConfigured(res.oauth_configured);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const connected = searchParams.get("connected");
    const oauthErr = searchParams.get("oauth_error");
    if (connected) setNotice(`Connected YouTube channel: ${connected}`);
    if (oauthErr) setError(`OAuth failed: ${oauthErr}`);
    load();
  }, [searchParams]);

  const startOAuth = async (reconnectId?: string) => {
    setError(null);
    try {
      const url = reconnectId
        ? `/api/accounts/oauth/start?reconnect_account_id=${encodeURIComponent(reconnectId)}`
        : "/api/accounts/oauth/start";
      const res = await api.post<{ authorization_url: string }>(url);
      window.location.href = res.authorization_url;
    } catch (err: any) {
      setError(err.message);
    }
  };

  const refreshAccount = async (id: string) => {
    try {
      await api.post(`/api/accounts/${id}/refresh`);
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const disconnectAccount = async (id: string, title: string) => {
    if (!window.confirm(`Disconnect YouTube channel '${title}'? Its credentials will be cleared.`)) return;
    try {
      await api.delete(`/api/accounts/${id}`);
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">YouTube Accounts</h1>
          <p className="text-sm text-slate-400">
            Connect multiple YouTube channels independently via official Google OAuth 2.0. Tokens are encrypted and never shared between channels.
          </p>
        </div>
        <button
          onClick={() => startOAuth()}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-sm font-medium text-white"
        >
          <UserPlus className="h-4 w-4" />
          Connect YouTube Channel
        </button>
      </div>

      {!oauthConfigured && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 flex items-start gap-3 text-sm text-amber-200">
          <ShieldAlert className="h-5 w-5 shrink-0 mt-0.5" />
          <div>
            <strong>Google OAuth Client Credentials Required:</strong> Go to{" "}
            <a href="/settings" className="underline font-semibold">Settings</a> and enter your Google Cloud OAuth Client ID and Client Secret before connecting channels.
          </div>
        </div>
      )}

      {notice && (
        <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-200">
          {notice}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">
          {error}
        </div>
      )}

      {loading ? (
        <div className="text-slate-400">Loading connected accounts...</div>
      ) : accounts.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-700 bg-slate-900/40 p-10 text-center space-y-2">
          <p className="text-slate-300 font-medium">No YouTube channels connected yet.</p>
          <p className="text-sm text-slate-500">
            Click "Connect YouTube Channel" to authorize your first Google account via OAuth 2.0.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {accounts.map((acct) => (
            <div key={acct.id} className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-4">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0">
                  {acct.thumbnail_url ? (
                    <img src={acct.thumbnail_url} alt="" className="h-12 w-12 rounded-full object-cover border border-slate-700" />
                  ) : (
                    <div className="h-12 w-12 rounded-full bg-slate-800 flex items-center justify-center font-bold text-lg">
                      {acct.channel_title.slice(0, 1).toUpperCase()}
                    </div>
                  )}
                  <div className="min-w-0">
                    <h3 className="font-semibold text-white truncate">{acct.channel_title}</h3>
                    <div className="text-xs text-slate-400 font-mono truncate">{acct.channel_id}</div>
                    <a
                      href={acct.channel_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-xs text-indigo-400 hover:underline mt-0.5"
                    >
                      Open Channel <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                </div>
                <StatusBadge status={acct.status} />
              </div>

              <div className="grid grid-cols-2 gap-2 text-xs rounded-lg bg-slate-950/60 p-3 border border-slate-800/80">
                <div>
                  <span className="text-slate-500">Token Expiry:</span>
                  <div className="text-slate-200">{formatInTimezone(acct.token_expires_at)}</div>
                </div>
                <div>
                  <span className="text-slate-500">Daily Upload Limit:</span>
                  <div className="text-slate-200">{acct.daily_upload_limit} videos/day</div>
                </div>
              </div>

              {acct.last_error && (
                <div className="text-xs text-rose-300 bg-rose-500/10 border border-rose-500/30 rounded-lg p-2.5">
                  {acct.last_error}
                </div>
              )}

              <div className="flex flex-wrap gap-2 pt-1">
                <button
                  onClick={() => refreshAccount(acct.id)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-700 text-xs text-slate-200 hover:bg-slate-800"
                >
                  <RefreshCw className="h-3.5 w-3.5" /> Check / Refresh
                </button>
                <button
                  onClick={() => startOAuth(acct.id)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-indigo-500/40 bg-indigo-500/10 text-xs text-indigo-300 hover:bg-indigo-500/20"
                >
                  <Link2 className="h-3.5 w-3.5" /> Reconnect
                </button>
                <button
                  onClick={() => disconnectAccount(acct.id, acct.channel_title)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-rose-500/40 text-xs text-rose-300 hover:bg-rose-500/10 ml-auto"
                >
                  <Trash2 className="h-3.5 w-3.5" /> Disconnect
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
