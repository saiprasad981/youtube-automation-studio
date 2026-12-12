import React, { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import { api, formatInTimezone } from "../services/api";
import { RewardSubmission } from "../types/studio";
import { StatusBadge } from "../components/StatusBadge";

export const SubmissionHistoryPage: React.FC = () => {
  const [submissions, setSubmissions] = useState<RewardSubmission[]>([]);

  useEffect(() => {
    api.get<{ submissions: RewardSubmission[] }>("/api/rewards/submissions").then((r) => setSubmissions(r.submissions));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Submission History</h1>
        <p className="text-sm text-slate-400">Audit trail of all Whop Content Rewards submissions, statuses, and rejection details.</p>
      </div>

      <div className="rounded-xl border border-slate-800 bg-[#0e1525] overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-950/70 text-slate-400 uppercase">
            <tr>
              <th className="p-3">Campaign</th>
              <th className="p-3">Channel</th>
              <th className="p-3">Video URL</th>
              <th className="p-3">Method</th>
              <th className="p-3">Submission ID</th>
              <th className="p-3">Status</th>
              <th className="p-3">Submitted At</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {submissions.length === 0 ? (
              <tr><td colSpan={7} className="p-8 text-center text-slate-500">No Content Rewards submissions yet.</td></tr>
            ) : (
              submissions.map((s) => (
                <tr key={s.id} className="hover:bg-slate-900/50">
                  <td className="p-3 font-medium text-white">{s.campaign_name}</td>
                  <td className="p-3 text-slate-300">{s.channel_title}</td>
                  <td className="p-3">
                    {s.youtube_url ? (
                      <a href={s.youtube_url} target="_blank" rel="noreferrer" className="text-indigo-400 hover:underline inline-flex items-center gap-1">
                        {s.youtube_video_id} <ExternalLink className="h-3 w-3" />
                      </a>
                    ) : "—"}
                  </td>
                  <td className="p-3 text-slate-300">{s.submission_method}</td>
                  <td className="p-3 font-mono text-slate-400">{s.external_submission_id || "—"}</td>
                  <td className="p-3">
                    <StatusBadge status={s.status} />
                    {s.rejection_reason && <div className="text-[11px] text-rose-300 mt-1">{s.rejection_reason}</div>}
                  </td>
                  <td className="p-3 text-slate-400">{formatInTimezone(s.submitted_at || s.created_at)}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
