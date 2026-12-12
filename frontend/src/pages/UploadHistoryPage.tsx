import React, { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import { api, formatInTimezone } from "../services/api";
import { StatusBadge } from "../components/StatusBadge";

export const UploadHistoryPage: React.FC = () => {
  const [history, setHistory] = useState<any[]>([]);

  useEffect(() => {
    api.get<{ history: any[] }>("/api/uploads/history").then((r) => setHistory(r.history));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Upload History</h1>
        <p className="text-sm text-slate-400">Verified upload records and canonical YouTube URLs per channel.</p>
      </div>

      <div className="rounded-xl border border-slate-800 bg-[#0e1525] overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-950/70 text-slate-400 uppercase">
            <tr>
              <th className="p-3">Title</th>
              <th className="p-3">Channel</th>
              <th className="p-3">YouTube URL</th>
              <th className="p-3">Privacy</th>
              <th className="p-3">Status</th>
              <th className="p-3">Verified</th>
              <th className="p-3">Timestamp</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {history.length === 0 ? (
              <tr><td colSpan={7} className="p-8 text-center text-slate-500">No uploads recorded yet.</td></tr>
            ) : (
              history.map((h) => (
                <tr key={h.id} className="hover:bg-slate-900/50">
                  <td className="p-3 font-medium text-white">{h.title}</td>
                  <td className="p-3 text-slate-300">{h.channel_title}</td>
                  <td className="p-3">
                    {h.youtube_url ? (
                      <a href={h.youtube_url} target="_blank" rel="noreferrer" className="text-indigo-400 hover:underline inline-flex items-center gap-1">
                        {h.youtube_video_id} <ExternalLink className="h-3 w-3" />
                      </a>
                    ) : "—"}
                  </td>
                  <td className="p-3 text-slate-300">{h.privacy_status}</td>
                  <td className="p-3"><StatusBadge status={h.status} /></td>
                  <td className="p-3 text-emerald-400">{h.verified ? "Yes" : "No"}</td>
                  <td className="p-3 text-slate-400">{formatInTimezone(h.created_at)}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
