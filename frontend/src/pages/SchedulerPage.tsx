import React, { useEffect, useState } from "react";
import { Calendar, Clock, Plus, Sparkles, Trash2 } from "lucide-react";
import { api, formatInTimezone } from "../services/api";
import { ScheduleItem, ScheduleRule, VideoItem, YouTubeAccount } from "../types/studio";
import { StatusBadge } from "../components/StatusBadge";

export const SchedulerPage: React.FC = () => {
  const [rules, setRules] = useState<ScheduleRule[]>([]);
  const [schedules, setSchedules] = useState<ScheduleItem[]>([]);
  const [videos, setVideos] = useState<VideoItem[]>([]);
  const [accounts, setAccounts] = useState<YouTubeAccount[]>([]);
  const [viewMode, setViewMode] = useState<"month" | "week" | "day">("month");
  const [displayTz, setDisplayTz] = useState("Asia/Kolkata");
  const [dragScheduleId, setDragScheduleId] = useState<string | null>(null);

  // Manual schedule form
  const [formVideoId, setFormVideoId] = useState("");
  const [formAccountId, setFormAccountId] = useState("");
  const [formLocalDt, setFormLocalDt] = useState("");
  const [dryRun, setDryRun] = useState(true);

  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    try {
      const [sRes, vRes, aRes] = await Promise.all([
        api.get<{ channel_rules: ScheduleRule[]; schedules: ScheduleItem[] }>("/api/schedules"),
        api.get<{ videos: VideoItem[] }>("/api/videos"),
        api.get<{ accounts: YouTubeAccount[] }>("/api/accounts"),
      ]);
      setRules(sRes.channel_rules);
      setSchedules(sRes.schedules);
      setVideos(vRes.videos);
      setAccounts(aRes.accounts);
      if (!formVideoId && vRes.videos.length) setFormVideoId(vRes.videos[0].id);
      if (!formAccountId && aRes.accounts.length) setFormAccountId(aRes.accounts[0].id);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const saveRule = async (rule: ScheduleRule) => {
    setErr(null);
    try {
      await api.put(`/api/schedules/rules/${rule.account_id}`, {
        timezone: rule.timezone,
        daily_limit: rule.daily_limit,
        posting_times: rule.posting_times,
      });
      setMsg(`Updated posting schedule rule for ${rule.channel_title}.`);
      await load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const createSchedule = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await api.post("/api/schedules", {
        video_id: formVideoId,
        account_id: formAccountId,
        scheduled_at_local: formLocalDt,
        timezone: displayTz,
        dry_run: dryRun,
      });
      setMsg("Scheduled video upload & publishAt.");
      await load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const autoAssign = async () => {
    if (!formAccountId || videos.length === 0) return;
    setErr(null);
    try {
      const res = await api.post<{ scheduled_count: number }>("/api/schedules/auto-assign", {
        video_ids: videos.slice(0, 5).map((v) => v.id),
        account_id: formAccountId,
        dry_run: dryRun,
      });
      setMsg(`Auto-scheduled ${res.scheduled_count} video(s) using channel posting rules.`);
      await load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const moveScheduleToDate = async (dateStr: string) => {
    if (!dragScheduleId) return;
    const item = schedules.find((s) => s.id === dragScheduleId);
    setDragScheduleId(null);
    if (!item || !item.scheduled_at_utc) return;
    const oldTime = item.scheduled_at_utc.slice(11, 19) || "10:00:00";
    const newIso = `${dateStr}T${oldTime}Z`;
    try {
      await api.patch(`/api/schedules/${item.id}`, { scheduled_at_utc: newIso });
      setMsg(`Rescheduled '${item.video_filename}' to ${dateStr}.`);
      await load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  // Generate 14 upcoming days for interactive drag-and-drop calendar grid
  const today = new Date();
  const daysCount = viewMode === "day" ? 1 : viewMode === "week" ? 7 : 14;
  const calendarDays = Array.from({ length: daysCount }, (_, idx) => {
    const d = new Date(today);
    d.setDate(today.getDate() + idx);
    return d.toISOString().slice(0, 10);
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Smart Scheduler</h1>
          <p className="text-sm text-slate-400">
            Per-channel posting rules, conflict detection, drag-and-drop calendar rescheduling, and UTC-backed YouTube publishAt.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={displayTz}
            onChange={(e) => setDisplayTz(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200"
          >
            <option value="Asia/Kolkata">Asia/Kolkata (IST)</option>
            <option value="America/New_York">America/New_York (EST)</option>
            <option value="America/Los_Angeles">America/Los_Angeles (PST)</option>
            <option value="UTC">UTC</option>
          </select>
          <div className="inline-flex rounded-lg border border-slate-700 bg-slate-900 p-0.5 text-xs">
            {(["month", "week", "day"] as const).map((m) => (
              <button
                key={m}
                onClick={() => setViewMode(m)}
                className={`px-2.5 py-1 rounded-md capitalize ${
                  viewMode === m ? "bg-indigo-600 text-white" : "text-slate-400"
                }`}
              >
                {m}
              </button>
            ))}
          </div>
        </div>
      </div>

      {msg && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-200">{msg}</div>}
      {err && <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">{err}</div>}

      {/* Schedule Creator & Channel Posting Frequency Rules */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form onSubmit={createSchedule} className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <div className="text-sm font-semibold text-white flex items-center gap-2">
            <Plus className="h-4 w-4 text-indigo-400" /> Schedule Individual Video
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <select
              value={formVideoId}
              onChange={(e) => setFormVideoId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-200"
            >
              {videos.map((v) => (
                <option key={v.id} value={v.id}>{v.filename}</option>
              ))}
            </select>
            <select
              value={formAccountId}
              onChange={(e) => setFormAccountId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-200"
            >
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>{a.channel_title}</option>
              ))}
            </select>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <input
              type="datetime-local"
              value={formLocalDt}
              onChange={(e) => setFormLocalDt(e.target.value)}
              required
              className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
            />
            <label className="inline-flex items-center gap-1.5 text-xs text-slate-300">
              <input type="checkbox" checked={dryRun} onChange={(e) => setDryRun(e.target.checked)} />
              Dry-Run
            </label>
            <button type="submit" className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white">
              Schedule
            </button>
            <button
              type="button"
              onClick={autoAssign}
              className="inline-flex items-center gap-1 px-3 py-2 rounded-lg border border-violet-500/40 bg-violet-500/10 text-xs text-violet-200"
            >
              <Sparkles className="h-3.5 w-3.5" /> Auto-Slot First 5
            </button>
          </div>
        </form>

        <div className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <div className="text-sm font-semibold text-white flex items-center gap-2">
            <Clock className="h-4 w-4 text-sky-400" /> Per-Channel Daily Rules
          </div>
          {rules.length === 0 ? (
            <p className="text-xs text-slate-500">Connect YouTube channels to configure daily posting frequency.</p>
          ) : (
            <div className="space-y-2.5">
              {rules.map((r, idx) => (
                <div key={r.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 flex flex-wrap items-center gap-2 text-xs">
                  <span className="font-semibold text-white w-36 truncate">{r.channel_title}</span>
                  <input
                    type="number"
                    min={1}
                    max={20}
                    value={r.daily_limit}
                    onChange={(e) => {
                      const next = [...rules];
                      next[idx] = { ...r, daily_limit: Number(e.target.value) };
                      setRules(next);
                    }}
                    className="w-16 rounded border border-slate-700 bg-slate-900 px-2 py-1 text-slate-200"
                  />
                  <span className="text-slate-400">/day</span>
                  <input
                    type="text"
                    value={r.posting_times.join(", ")}
                    onChange={(e) => {
                      const next = [...rules];
                      next[idx] = {
                        ...r,
                        posting_times: e.target.value.split(",").map((s) => s.trim()).filter(Boolean),
                      };
                      setRules(next);
                    }}
                    className="flex-1 min-w-[120px] rounded border border-slate-700 bg-slate-900 px-2 py-1 text-slate-200"
                    placeholder="10:00, 18:00"
                  />
                  <button
                    type="button"
                    onClick={() => saveRule(r)}
                    className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200"
                  >
                    Save
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Drag & Drop Calendar Grid */}
      <div className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
        <div className="text-sm font-semibold text-white flex items-center gap-2">
          <Calendar className="h-4 w-4 text-violet-400" />
          Publication Calendar (Drag & Drop cards between days)
        </div>
        <div className={`grid gap-3 ${viewMode === "day" ? "grid-cols-1" : "grid-cols-1 sm:grid-cols-2 lg:grid-cols-7"}`}>
          {calendarDays.map((dayStr) => {
            const dayItems = schedules.filter(
              (s) => s.scheduled_at_utc && s.scheduled_at_utc.slice(0, 10) === dayStr && s.status !== "cancelled"
            );
            return (
              <div
                key={dayStr}
                onDragOver={(e) => e.preventDefault()}
                onDrop={() => moveScheduleToDate(dayStr)}
                className="min-h-32 rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 space-y-2"
              >
                <div className="text-xs font-semibold text-slate-400 border-b border-slate-800 pb-1">{dayStr}</div>
                {dayItems.map((item) => (
                  <div
                    key={item.id}
                    draggable
                    onDragStart={() => setDragScheduleId(item.id)}
                    className="rounded border border-indigo-500/30 bg-indigo-500/10 p-2 text-[11px] cursor-grab space-y-1"
                  >
                    <div className="font-medium text-white truncate">{item.video_filename}</div>
                    <div className="text-slate-400 truncate">{item.channel_title}</div>
                    <div className="flex items-center justify-between">
                      <span className="text-violet-300">{formatInTimezone(item.scheduled_at_utc, displayTz)}</span>
                      <button
                        onClick={async () => {
                          await api.delete(`/api/schedules/${item.id}`);
                          load();
                        }}
                        className="text-rose-300 hover:text-rose-200"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                    <StatusBadge status={item.status} />
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
