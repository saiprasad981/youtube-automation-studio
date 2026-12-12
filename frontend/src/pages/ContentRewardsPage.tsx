import React, { useEffect, useState } from "react";
import { Award, CheckCircle, Clock, ExternalLink, Plus, RefreshCw, Send, ShieldCheck } from "lucide-react";
import { api, formatInTimezone } from "../services/api";
import { Campaign, RewardSubmission, YouTubeAccount } from "../types/studio";
import { StatusBadge } from "../components/StatusBadge";

export const ContentRewardsPage: React.FC = () => {
  const [whopConnected, setWhopConnected] = useState(false);
  const [whopTokenInput, setWhopTokenInput] = useState("");
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [submissions, setSubmissions] = useState<RewardSubmission[]>([]);
  const [accounts, setAccounts] = useState<YouTubeAccount[]>([]);

  // New Campaign form
  const [name, setName] = useState("");
  const [extId, setExtId] = useState("");
  const [platform, setPlatform] = useState("youtube");
  const [rewardRate, setRewardRate] = useState("");
  const [submissionUrl, setSubmissionUrl] = useState("");
  const [requirements, setRequirements] = useState("");
  const [autoSubmit, setAutoSubmit] = useState(true);

  const [confirmSubId, setConfirmSubId] = useState<string | null>(null);
  const [confirmExtSubId, setConfirmExtSubId] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    try {
      const [cfg, cRes, sRes, aRes] = await Promise.all([
        api.get<{ whop_connected: boolean }>("/api/rewards/config"),
        api.get<{ campaigns: Campaign[] }>("/api/rewards/campaigns"),
        api.get<{ submissions: RewardSubmission[] }>("/api/rewards/submissions"),
        api.get<{ accounts: YouTubeAccount[] }>("/api/accounts"),
      ]);
      setWhopConnected(cfg.whop_connected);
      setCampaigns(cRes.campaigns);
      setSubmissions(sRes.submissions);
      setAccounts(aRes.accounts);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  useEffect(() => {
    load();
    const timer = setInterval(load, 8000);
    return () => clearInterval(timer);
  }, []);

  const saveWhopToken = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    await api.post("/api/rewards/config", { api_token: whopTokenInput });
    setWhopTokenInput("");
    setMsg("Saved Whop token securely in secret store.");
    await load();
  };

  const syncWhop = async () => {
    setErr(null);
    try {
      const res = await api.post<{ synced_count: number }>("/api/rewards/campaigns/sync");
      setMsg(`Synced ${res.synced_count} campaign(s) from Whop Bounties API.`);
      await load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const createCampaign = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await api.post("/api/rewards/campaigns", {
        name,
        external_campaign_id: extId || null,
        platform,
        reward_rate: rewardRate,
        submission_url: submissionUrl || null,
        requirements_text: requirements,
        auto_submit_enabled: autoSubmit,
        max_submit_window_minutes: 30,
      });
      setName("");
      setExtId("");
      setRewardRate("");
      setSubmissionUrl("");
      setRequirements("");
      setMsg("Created Content Rewards campaign.");
      await load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const toggleAccountEligibility = async (campId: string, acctId: string, verified: boolean) => {
    await api.post(`/api/rewards/campaigns/${campId}/accounts`, {
      account_id: acctId,
      is_connected: verified,
      is_verified: verified,
      eligibility_status: verified ? "eligible" : "pending_check",
    });
    await load();
  };

  const launchBrowserAssist = async (subId: string) => {
    setErr(null);
    try {
      const res = await api.post<any>(`/api/rewards/submissions/${subId}/browser-assist`);
      setConfirmSubId(subId);
      setMsg(
        `Opened campaign page (${res.campaign_name}). YouTube URL (${res.youtube_url}) ${
          res.copied_to_clipboard ? "copied to clipboard" : "ready to copy"
        }. Complete submission and confirm below.`
      );
      await load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const confirmSubmitted = async () => {
    if (!confirmSubId) return;
    await api.post(`/api/rewards/submissions/${confirmSubId}/confirm`, {
      external_submission_id: confirmExtSubId || null,
    });
    setConfirmSubId(null);
    setConfirmExtSubId("");
    setMsg("Submission confirmed and recorded.");
    await load();
  };

  const urgentQueue = submissions.filter((s) =>
    ["waiting_for_publication", "waiting_for_submission", "submission_required", "submitting", "manual_action_required", "failed"].includes(s.status)
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Content Rewards Manager</h1>
          <p className="text-sm text-slate-400">
            Connect Whop Content Rewards campaigns, verify channel eligibility, and submit public YouTube URLs within the 30-minute deadline via official Whop API v1 or browser-assisted confirmation.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status={whopConnected ? "connected" : "disconnected"} label={whopConnected ? "Whop Token Configured" : "No Whop Token"} />
          <button
            onClick={syncWhop}
            disabled={!whopConnected}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 disabled:opacity-40 text-xs text-slate-200"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Sync Whop Bounties
          </button>
        </div>
      </div>

      {msg && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-200">{msg}</div>}
      {err && <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">{err}</div>}

      {/* Urgent Submission Queue (30-Minute Rule) */}
      <section className="rounded-xl border border-amber-500/30 bg-[#0e1525] p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Clock className="h-4 w-4 text-amber-400" />
            Urgent Submission Queue (30-Minute Post Deadline)
          </h2>
          <span className="text-xs text-slate-400">{urgentQueue.length} active item(s)</span>
        </div>

        {urgentQueue.length === 0 ? (
          <p className="text-sm text-slate-500">No urgent submissions waiting right now.</p>
        ) : (
          <div className="space-y-2.5">
            {urgentQueue.map((sub) => (
              <div key={sub.id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-4 flex flex-wrap items-center justify-between gap-4">
                <div className="min-w-0 space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-white">{sub.campaign_name}</span>
                    <StatusBadge status={sub.status} />
                  </div>
                  <div className="text-xs text-slate-400">
                    Channel: {sub.channel_title} • Video: {sub.video_filename}
                  </div>
                  {sub.youtube_url && (
                    <a href={sub.youtube_url} target="_blank" rel="noreferrer" className="text-xs text-indigo-400 hover:underline inline-flex items-center gap-1">
                      {sub.youtube_url} <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                  {sub.deadline_at && (
                    <div className="text-xs text-amber-300">
                      Submit before: {formatInTimezone(sub.deadline_at)}
                    </div>
                  )}
                  {sub.rejection_reason && (
                    <div className="text-xs text-rose-300">{sub.rejection_reason}</div>
                  )}
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    onClick={async () => {
                      await api.post(`/api/rewards/submissions/${sub.id}/submit-now`);
                      load();
                    }}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-medium text-white"
                  >
                    <Send className="h-3.5 w-3.5" /> Submit via API
                  </button>
                  <button
                    onClick={() => launchBrowserAssist(sub.id)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 hover:bg-amber-500/20 text-xs text-amber-200"
                  >
                    <ExternalLink className="h-3.5 w-3.5" /> Browser-Assisted Submit
                  </button>
                  <button
                    onClick={() => setConfirmSubId(sub.id)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 text-xs text-emerald-200"
                  >
                    <CheckCircle className="h-3.5 w-3.5" /> Confirm Submitted
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {confirmSubId && (
          <div className="rounded-lg border border-emerald-500/40 bg-emerald-950/20 p-4 space-y-2 text-xs">
            <div className="font-semibold text-emerald-200">Confirm Browser / Manual Whop Submission</div>
            <div className="flex flex-wrap gap-2">
              <input
                type="text"
                value={confirmExtSubId}
                onChange={(e) => setConfirmExtSubId(e.target.value)}
                placeholder="Optional Whop Submission ID (btys_...)"
                className="flex-1 rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-slate-200"
              />
              <button onClick={confirmSubmitted} className="px-3 py-1.5 rounded bg-emerald-600 text-white font-semibold">
                Mark Confirmed Submitted
              </button>
              <button onClick={() => setConfirmSubId(null)} className="px-3 py-1.5 rounded border border-slate-700 text-slate-300">
                Cancel
              </button>
            </div>
          </div>
        )}
      </section>

      {/* Whop Token + Manual Campaign Creator */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form onSubmit={saveWhopToken} className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <div className="text-sm font-semibold text-white flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-emerald-400" /> Whop Authorized Integration
          </div>
          <p className="text-xs text-slate-400">
            Provide a Whop User OAuth / Bearer token (stored encrypted in Credential Manager, never shown again). Note: Whop Bounties submission endpoints require a creator user token.
          </p>
          <div className="flex gap-2">
            <input
              type="password"
              value={whopTokenInput}
              onChange={(e) => setWhopTokenInput(e.target.value)}
              placeholder="Paste Whop Bearer token..."
              className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
            />
            <button type="submit" className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white">
              Save Token
            </button>
          </div>
        </form>

        <form onSubmit={createCampaign} className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <div className="text-sm font-semibold text-white flex items-center gap-2">
            <Plus className="h-4 w-4 text-indigo-400" /> Add / Configure Campaign
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Campaign Name"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-200"
            />
            <input
              type="text"
              value={extId}
              onChange={(e) => setExtId(e.target.value)}
              placeholder="Whop Bounty ID (bnty_... optional)"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-200"
            />
            <select
              value={platform}
              onChange={(e) => setPlatform(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-200"
            >
              <option value="youtube">YouTube</option>
              <option value="youtube_shorts">YouTube Shorts</option>
              <option value="all">All Platforms</option>
            </select>
            <input
              type="text"
              value={rewardRate}
              onChange={(e) => setRewardRate(e.target.value)}
              placeholder="Reward rate (e.g. $2 / 1k views)"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-200"
            />
          </div>
          <input
            type="url"
            value={submissionUrl}
            onChange={(e) => setSubmissionUrl(e.target.value)}
            placeholder="Campaign Submission Page URL (https://whop.com/...)"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
          />
          <textarea
            rows={2}
            value={requirements}
            onChange={(e) => setRequirements(e.target.value)}
            placeholder="Campaign requirements & eligibility notes..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
          />
          <div className="flex items-center justify-between">
            <label className="inline-flex items-center gap-2 text-xs text-slate-300">
              <input type="checkbox" checked={autoSubmit} onChange={(e) => setAutoSubmit(e.target.checked)} />
              Auto-submit via Whop API when video becomes public
            </label>
            <button type="submit" className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white">
              Add Campaign
            </button>
          </div>
        </form>
      </div>

      {/* Campaigns List & Channel Eligibility */}
      <section className="space-y-3">
        <h2 className="text-base font-semibold text-white flex items-center gap-2">
          <Award className="h-4 w-4 text-indigo-400" /> Configured Campaigns & Channel Eligibility
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {campaigns.map((camp) => (
            <div key={camp.id} className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="font-semibold text-white">{camp.name}</h3>
                  <div className="text-xs text-slate-400">
                    {camp.platform} • {camp.reward_rate || "Custom rate"} • Window: {camp.max_submit_window_minutes}m
                  </div>
                </div>
                <StatusBadge status={camp.status} />
              </div>
              {camp.requirements_text && <p className="text-xs text-slate-300">{camp.requirements_text}</p>}
              {camp.submission_url && (
                <a href={camp.submission_url} target="_blank" rel="noreferrer" className="text-xs text-indigo-400 hover:underline inline-flex items-center gap-1">
                  Campaign Page <ExternalLink className="h-3 w-3" />
                </a>
              )}
              <div className="pt-2 border-t border-slate-800 space-y-1.5">
                <div className="text-[11px] font-semibold text-slate-400 uppercase">Verified Connected YouTube Channels</div>
                {accounts.map((acct) => {
                  const link = camp.connected_accounts.find((ca) => ca.account_id === acct.id);
                  const isVerified = Boolean(link?.is_connected && link?.is_verified);
                  return (
                    <label key={acct.id} className="flex items-center justify-between text-xs text-slate-300 py-1">
                      <span>{acct.channel_title}</span>
                      <input
                        type="checkbox"
                        checked={isVerified}
                        onChange={(e) => toggleAccountEligibility(camp.id, acct.id, e.target.checked)}
                      />
                    </label>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
