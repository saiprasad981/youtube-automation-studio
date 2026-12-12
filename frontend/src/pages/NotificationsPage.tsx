import React, { useEffect, useState } from "react";
import { Bell, CheckCheck } from "lucide-react";
import { api, formatInTimezone } from "../services/api";
import { StudioNotification } from "../types/studio";
import { StatusBadge } from "../components/StatusBadge";

export const NotificationsPage: React.FC = () => {
  const [items, setItems] = useState<StudioNotification[]>([]);

  const load = async () => {
    const res = await api.get<{ notifications: StudioNotification[] }>("/api/notifications");
    setItems(res.notifications);
  };

  useEffect(() => {
    load();
  }, []);

  const markAll = async () => {
    await api.post("/api/notifications/read-all");
    await load();
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Notifications</h1>
          <p className="text-sm text-slate-400">Real-time upload events, OAuth alerts, AI errors, and urgent Content Rewards deadlines.</p>
        </div>
        <button
          onClick={markAll}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 text-xs text-slate-200"
        >
          <CheckCheck className="h-4 w-4" /> Mark All Read
        </button>
      </div>

      <div className="space-y-2.5">
        {items.length === 0 ? (
          <div className="rounded-xl border border-slate-800 bg-[#0e1525] p-8 text-center text-slate-500">
            No notifications yet.
          </div>
        ) : (
          items.map((n) => (
            <div
              key={n.id}
              className={`rounded-xl border p-4 flex items-start justify-between gap-4 ${
                n.severity === "urgent"
                  ? "border-rose-500/50 bg-rose-950/20"
                  : n.is_read
                  ? "border-slate-800 bg-[#0e1525]/60"
                  : "border-indigo-500/40 bg-[#0e1525]"
              }`}
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <Bell className="h-4 w-4 text-indigo-400" />
                  <span className="font-semibold text-white text-sm">{n.title}</span>
                  <StatusBadge status={n.severity} />
                </div>
                <p className="text-xs text-slate-300">{n.message}</p>
                <div className="text-[11px] text-slate-500">{formatInTimezone(n.created_at)}</div>
              </div>
              {!n.is_read && (
                <button
                  onClick={async () => {
                    await api.post(`/api/notifications/${n.id}/read`);
                    load();
                  }}
                  className="text-xs text-indigo-400 hover:underline shrink-0"
                >
                  Mark read
                </button>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
};
