import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertCircle,
  Award,
  CalendarClock,
  CheckCircle2,
  Cpu,
  Film,
  RefreshCw,
  UploadCloud,
  Users,
} from "lucide-react";
import { api, formatInTimezone } from "../services/api";
import { StatusBadge } from "../components/StatusBadge";

interface DashboardData {
  summary: {
    connected_accounts: number;
    total_accounts: number;
    total_videos: number;
    waiting_for_upload: number;
    uploads_in_progress: number;
    successfully_uploaded: number;
    scheduled_videos: number;
    publicly_published: number;
    pending_submissions: number;
    successful_submissions: number;
    failed_jobs: number;
    unread_notifications: number;
  };
  recent_uploads: any[];
  upcoming_scheduled: any[];
  active_jobs: any[];
  submission_alerts: any[];
  failed_jobs: any[];
  account_health: any[];
  ai_provider_health: any[];
  workers: Record<string, { running: boolean; alive: boolean; last_tick: string | null; last_error: string | null }>;
}

export const DashboardPage: React.FC = () => {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const res = await api.get<DashboardData>("/api/dashboard");
      setData(res);
      setError(null);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const timer = setInterval(load, 8000);
    return () => clearInterval(timer);
  }, []);

  if (loading && !data) {
    return <div className="text-slate-400">Loading studio dashboard...</div>;
  }

  const s = data?.summary;
  const cards = [
    { label: "Connected Accounts", value: s?.connected_accounts ?? 0, icon: Users, color: "text-sky-400", to: "/accounts" },
    { label: "Videos in Library", value: s?.total_videos ?? 0, icon: Film, color: "text-indigo-400", to: "/library" },
    { label: "Waiting for Upload", value: s?.waiting_for_upload ?? 0, icon: UploadCloud, color: "text-slate-300", to: "/upload-queue" },
    { label: "Uploads in Progress", value: s?.uploads_in_progress ?? 0, icon: Activity, color: "text-amber-400", to: "/upload-queue" },
    { label: "Successfully Uploaded", value: s?.successfully_uploaded ?? 0, icon: CheckCircle2, color: "text-emerald-400", to: "/upload-history" },
    { label: "Scheduled Videos", value: s?.scheduled_videos ?? 0, icon: CalendarClock, color: "text-violet-400", to: "/scheduler" },
    { label: "Publicly Published", value: s?.publicly_published ?? 0, icon: CheckCircle2, color: "text-teal-400", to: "/upload-history" },
    { label: "Pending Submissions", value: s?.pending_submissions ?? 0, icon: Award, color: "text-orange-400", to: "/content-rewards" },
    { label: "Successful Submissions", value: s?.successful_submissions ?? 0, icon: Award, color: "text-emerald-400", to: "/submission-history" },
    { label: "Failed Jobs", value: s?.failed_jobs ?? 0, icon: AlertCircle, color: "text-rose-400", to: "/upload-queue" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Studio Overview</h1>
          <p className="text-sm text-slate-400">
            Multi-account YouTube publishing, smart scheduling, and Whop Content Rewards automation.
          </p>
        </div>
        <button
          onClick={load}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 text-sm text-slate-200"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">
          {error}
        </div>
      )}

      {/* 10 Summary Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <Link
              key={c.label}
              to={c.to}
              className="rounded-xl border border-slate-800 bg-[#0e1525] p-4 hover:border-slate-700 transition"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs text-slate-400">{c.label}</span>
                <Icon className={`h-4 w-4 ${c.color}`} />
              </div>
              <div className="mt-2 text-2xl font-bold text-white">{c.value}</div>
            </Link>
          );
        })}
      </div>

      {/* Main Dashboard Sections */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Urgent Submission Alerts */}
        <section className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Award className="h-4 w-4 text-orange-400" />
              Content Rewards Submission Alerts
            </h2>
            <Link to="/content-rewards" className="text-xs text-indigo-400 hover:underline">
              Open Manager
            </Link>
          </div>
          {!data?.submission_alerts?.length ? (
            <p className="text-sm text-slate-500">No pending or urgent Content Rewards submissions.</p>
          ) : (
            <div className="space-y-2">
              {data.submission_alerts.map((sub) => (
                <div key={sub.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-xs text-slate-300 truncate">{sub.youtube_url || "Awaiting URL"}</div>
                    <div className="text-[11px] text-slate-400">
                      Deadline: {formatInTimezone(sub.deadline_at)}
                    </div>
                  </div>
                  <StatusBadge status={sub.status} />
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Active Upload Jobs */}
        <section className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <UploadCloud className="h-4 w-4 text-amber-400" />
              Active Upload Jobs
            </h2>
            <Link to="/upload-queue" className="text-xs text-indigo-400 hover:underline">
              View Queue
            </Link>
          </div>
          {!data?.active_jobs?.length ? (
            <p className="text-sm text-slate-500">No uploads currently active or queued.</p>
          ) : (
            <div className="space-y-2.5">
              {data.active_jobs.map((job) => (
                <div key={job.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium text-slate-200 truncate">{job.title}</span>
                    <StatusBadge status={job.status} />
                  </div>
                  <div className="flex items-center justify-between text-xs text-slate-400">
                    <span>{job.channel}{job.dry_run ? " (Dry Run)" : ""}</span>
                    <span>{job.progress_pct?.toFixed(0) ?? 0}%</span>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
                    <div
                      className="h-full bg-indigo-500 transition-all"
                      style={{ width: `${Math.min(100, job.progress_pct || 0)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Recent Uploads */}
        <section className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-white">Recent Uploads</h2>
            <Link to="/upload-history" className="text-xs text-indigo-400 hover:underline">
              Full History
            </Link>
          </div>
          {!data?.recent_uploads?.length ? (
            <p className="text-sm text-slate-500">No verified uploads yet.</p>
          ) : (
            <div className="space-y-2">
              {data.recent_uploads.map((u) => (
                <div key={u.id} className="flex items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-slate-200 truncate">{u.title}</div>
                    <div className="text-xs text-slate-400">{u.channel}</div>
                  </div>
                  <StatusBadge status={u.status} />
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Upcoming Scheduled Videos */}
        <section className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-white">Upcoming Scheduled Videos</h2>
            <Link to="/scheduler" className="text-xs text-indigo-400 hover:underline">
              Scheduler
            </Link>
          </div>
          {!data?.upcoming_scheduled?.length ? (
            <p className="text-sm text-slate-500">No upcoming scheduled publications.</p>
          ) : (
            <div className="space-y-2">
              {data.upcoming_scheduled.map((s) => (
                <div key={s.id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-slate-200 truncate">{s.title}</div>
                    <div className="text-xs text-slate-400">{s.channel}</div>
                  </div>
                  <span className="text-xs text-violet-300 shrink-0">
                    {formatInTimezone(s.scheduled_publish_at)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Account Health */}
        <section className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Users className="h-4 w-4 text-sky-400" />
              Account Health
            </h2>
            <Link to="/accounts" className="text-xs text-indigo-400 hover:underline">
              Manage
            </Link>
          </div>
          {!data?.account_health?.length ? (
            <p className="text-sm text-slate-500">No YouTube channels connected.</p>
          ) : (
            <div className="space-y-2">
              {data.account_health.map((a) => (
                <div key={a.id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-slate-200 truncate">{a.channel_title}</div>
                    <div className="text-[11px] text-slate-500">{a.channel_id}</div>
                  </div>
                  <StatusBadge status={a.status} />
                </div>
              ))}
            </div>
          )}
        </section>

        {/* AI Provider Health & Failed Jobs */}
        <section className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Cpu className="h-4 w-4 text-emerald-400" />
              AI Provider Health & Failed Jobs
            </h2>
            <Link to="/ai-models" className="text-xs text-indigo-400 hover:underline">
              AI Manager
            </Link>
          </div>
          <div className="space-y-2">
            {data?.ai_provider_health?.map((p) => (
              <div key={p.id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 text-sm">
                <div>
                  <span className="font-medium text-slate-200">{p.nickname}</span>
                  <span className="ml-2 text-xs text-slate-500 uppercase">{p.provider}</span>
                </div>
                <StatusBadge status={p.last_error ? "failed" : p.enabled ? "connected" : "paused"} label={p.last_error ? "Error" : p.enabled ? "Ready" : "Disabled"} />
              </div>
            ))}
            {data?.failed_jobs?.map((f) => (
              <div key={f.id} className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-2.5 text-xs text-rose-200">
                <strong>Failed:</strong> {f.title} ({f.channel}) — {f.error_code || f.error_message}
              </div>
            ))}
            {!data?.ai_provider_health?.length && !data?.failed_jobs?.length && (
              <p className="text-sm text-slate-500">No AI providers configured and zero failed jobs.</p>
            )}
          </div>
        </section>
      </div>
    </div>
  );
};
