import React from "react";

const VARIANT_STYLES: Record<string, string> = {
  connected: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  publicly_published: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  approved: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  submitted: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  pending_review: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  scheduled: "bg-violet-500/15 text-violet-300 border-violet-500/30",
  uploaded_private: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
  uploading: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  processing: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  submitting: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  upload_pending: "bg-slate-700/60 text-slate-300 border-slate-600",
  waiting_for_publication: "bg-slate-700/60 text-slate-300 border-slate-600",
  waiting_for_submission: "bg-amber-500/20 text-amber-200 border-amber-400/40",
  submission_required: "bg-orange-500/20 text-orange-200 border-orange-400/50",
  manual_action_required: "bg-rose-500/20 text-rose-200 border-rose-400/50",
  urgent: "bg-rose-500/20 text-rose-200 border-rose-400/50",
  failed: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  rejected: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  revoked: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  expired: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  disconnected: "bg-slate-800 text-slate-400 border-slate-700",
  cancelled: "bg-slate-800 text-slate-400 border-slate-700",
  paused: "bg-yellow-500/15 text-yellow-300 border-yellow-500/30",
  active: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
};

export const StatusBadge: React.FC<{ status: string; label?: string }> = ({ status, label }) => {
  const cls = VARIANT_STYLES[status] || "bg-slate-800 text-slate-300 border-slate-700";
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${cls}`}>
      {label || status.replace(/_/g, " ")}
    </span>
  );
};
