import React, { useEffect, useState } from "react";
import { CheckCircle2, Pause, Play, RefreshCw, RotateCw, XCircle } from "lucide-react";
import { api, formatBytes } from "../services/api";
import { UploadJob } from "../types/studio";
import { StatusBadge } from "../components/StatusBadge";

export const UploadQueuePage: React.FC = () => {
  const [jobs, setJobs] = useState<UploadJob[]>([]);
  const [throttling, setThrottling] = useState<Record<string, number>>({});
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const res = await api.get<{ jobs: UploadJob[]; throttling: Record<string, number> }>("/api/uploads/queue");
      setJobs(res.jobs);
      setThrottling(res.throttling);
    } catch (err: any) {
      setError(err.message);
    }
  };

  useEffect(() => {
    load();
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, []);

  const act = async (jobId: string, action: string) => {
    try {
      await api.post(`/api/uploads/${jobId}/${action}`);
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Upload Queue</h1>
          <p className="text-sm text-slate-400">
            Resumable multi-channel YouTube uploads with duplicate prevention, throttling, and post-upload verification.
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs text-slate-400">
          <span>Max concurrent: {throttling.max_concurrent_uploads ?? 1}</span>
          <span>• Delay: {throttling.upload_delay_seconds ?? 15}s</span>
          <span>• Max/hr: {throttling.max_uploads_per_hour ?? 10}</span>
          <button
            onClick={load}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-700 bg-slate-900 text-slate-200"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        </div>
      </div>

      {error && <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">{error}</div>}

      <div className="space-y-3">
        {jobs.length === 0 ? (
          <div className="rounded-xl border border-slate-800 bg-[#0e1525] p-8 text-center text-slate-500">
            Upload queue is empty. Select videos in Video Library to queue uploads.
          </div>
        ) : (
          jobs.map((job) => (
            <div key={job.id} className="rounded-xl border border-slate-800 bg-[#0e1525] p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-white truncate">{job.title || job.video_filename}</span>
                    {job.dry_run && (
                      <span className="px-2 py-0.5 rounded bg-slate-800 text-[10px] text-slate-300 border border-slate-700">
                        DRY RUN
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-slate-400 mt-0.5">
                    Channel: <strong className="text-slate-200">{job.channel_title}</strong> • File: {job.video_filename} ({formatBytes(job.total_bytes)})
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={job.status} />
                  {job.youtube_url && (
                    <a
                      href={job.youtube_url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-xs text-indigo-400 hover:underline"
                    >
                      {job.youtube_video_id}
                    </a>
                  )}
                </div>
              </div>

              <div className="space-y-1">
                <div className="flex justify-between text-xs text-slate-400">
                  <span>
                    {formatBytes(job.bytes_uploaded)} / {formatBytes(job.total_bytes)}
                    {job.upload_speed_bps > 0 ? ` • ${formatBytes(job.upload_speed_bps)}/s` : ""}
                    {job.eta_seconds ? ` • ETA ${job.eta_seconds}s` : ""}
                  </span>
                  <span>{job.progress_pct.toFixed(1)}%</span>
                </div>
                <div className="h-2 w-full rounded-full bg-slate-800 overflow-hidden">
                  <div
                    className={`h-full transition-all ${job.status === "failed" ? "bg-rose-500" : "bg-indigo-500"}`}
                    style={{ width: `${Math.min(100, job.progress_pct)}%` }}
                  />
                </div>
              </div>

              {job.error_message && (
                <div className="text-xs text-rose-300 bg-rose-500/10 border border-rose-500/30 rounded-lg p-2">
                  {job.error_code}: {job.error_message} (Retries: {job.retry_count}/{job.max_retries})
                </div>
              )}

              <div className="flex flex-wrap gap-2">
                {(job.status === "upload_pending" || job.status === "uploading") && (
                  <button
                    onClick={() => act(job.id, "pause")}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-700 text-xs text-slate-200 hover:bg-slate-800"
                  >
                    <Pause className="h-3 w-3" /> Pause
                  </button>
                )}
                {job.status === "paused" && (
                  <button
                    onClick={() => act(job.id, "resume")}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-emerald-500/40 text-xs text-emerald-300 hover:bg-emerald-500/10"
                  >
                    <Play className="h-3 w-3" /> Resume
                  </button>
                )}
                {(job.status === "failed" || job.status === "cancelled") && (
                  <button
                    onClick={() => act(job.id, "retry")}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-amber-500/40 text-xs text-amber-300 hover:bg-amber-500/10"
                  >
                    <RotateCw className="h-3 w-3" /> Retry
                  </button>
                )}
                {(job.status === "upload_pending" || job.status === "paused") && (
                  <button
                    onClick={() => act(job.id, "cancel")}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-rose-500/40 text-xs text-rose-300 hover:bg-rose-500/10"
                  >
                    <XCircle className="h-3 w-3" /> Cancel
                  </button>
                )}
                {job.youtube_video_id && !job.dry_run && (
                  <button
                    onClick={() => act(job.id, "verify")}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-sky-500/40 text-xs text-sky-300 hover:bg-sky-500/10"
                  >
                    <CheckCircle2 className="h-3 w-3" /> Verify Status
                  </button>
                )}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
};
