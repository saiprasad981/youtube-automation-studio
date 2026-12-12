import React from "react";
import { AlertTriangle, ShieldCheck } from "lucide-react";
import { VideoItem, YouTubeAccount } from "../types/studio";

interface Props {
  open: boolean;
  videos: VideoItem[];
  accounts: YouTubeAccount[];
  dryRun: boolean;
  onToggleDryRun: (val: boolean) => void;
  onCancel: () => void;
  onConfirm: () => void;
  submitting?: boolean;
}

export const BulkUploadConfirmModal: React.FC<Props> = ({
  open,
  videos,
  accounts,
  dryRun,
  onToggleDryRun,
  onCancel,
  onConfirm,
  submitting,
}) => {
  if (!open) return null;
  const totalJobs = videos.length * accounts.length;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <div className="w-full max-w-xl rounded-2xl border border-slate-700 bg-slate-900 p-6 shadow-2xl space-y-4">
        <div className="flex items-start gap-3">
          <div className="p-2.5 rounded-xl bg-amber-500/15 text-amber-300">
            <AlertTriangle className="h-6 w-6" />
          </div>
          <div>
            <h3 className="text-lg font-semibold text-white">Confirm Bulk Upload Queue</h3>
            <p className="text-sm text-slate-400 mt-1">
              You are about to queue <strong>{videos.length}</strong> video(s) across{" "}
              <strong>{accounts.length}</strong> YouTube channel(s) ({totalJobs} total upload job(s)).
            </p>
          </div>
        </div>

        <div className="max-h-40 overflow-y-auto rounded-lg border border-slate-800 bg-slate-950/70 p-3 space-y-1 text-xs text-slate-300">
          {videos.map((v) => (
            <div key={v.id} className="flex justify-between">
              <span className="truncate pr-2">{v.metadata?.title || v.filename}</span>
              <span className="text-slate-500 shrink-0">{v.metadata?.privacy_status || "private"}</span>
            </div>
          ))}
        </div>

        <label className="flex items-start gap-3 rounded-xl border border-slate-700 bg-slate-950/60 p-3 cursor-pointer">
          <input
            type="checkbox"
            checked={dryRun}
            onChange={(e) => onToggleDryRun(e.target.checked)}
            className="mt-0.5 h-4 w-4 rounded border-slate-600 bg-slate-900 text-indigo-500"
          />
          <div>
            <div className="text-sm font-medium text-slate-100 flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
              Safe Dry-Run Mode
            </div>
            <p className="text-xs text-slate-400">
              Simulates upload progress and verification without publishing real videos to YouTube or submitting campaigns.
            </p>
          </div>
        </label>

        <div className="flex justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={onCancel}
            className="px-4 py-2 rounded-lg border border-slate-700 text-sm text-slate-300 hover:bg-slate-800"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={submitting || totalJobs === 0}
            onClick={onConfirm}
            className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-sm font-medium text-white"
          >
            {submitting ? "Queuing..." : dryRun ? "Start Dry-Run Queue" : "Confirm & Start Live Uploads"}
          </button>
        </div>
      </div>
    </div>
  );
};
