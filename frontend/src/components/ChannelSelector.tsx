import React from "react";
import { YouTubeAccount } from "../types/studio";
import { StatusBadge } from "./StatusBadge";

interface Props {
  accounts: YouTubeAccount[];
  selectedIds: string[];
  onChange: (ids: string[]) => void;
  title?: string;
}

export const ChannelSelector: React.FC<Props> = ({
  accounts,
  selectedIds,
  onChange,
  title = "Target YouTube Channels",
}) => {
  const toggle = (id: string) => {
    if (selectedIds.includes(id)) {
      onChange(selectedIds.filter((x) => x !== id));
    } else {
      onChange([...selectedIds, id]);
    }
  };

  return (
    <div className="space-y-2">
      <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">{title}</div>
      {accounts.length === 0 ? (
        <div className="text-sm text-slate-400 border border-slate-800 rounded-lg p-3 bg-slate-900/50">
          No YouTube channels connected yet. Connect channels in YouTube Accounts.
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          {accounts.map((acct) => {
            const checked = selectedIds.includes(acct.id);
            return (
              <label
                key={acct.id}
                className={`flex items-center gap-3 p-2.5 rounded-lg border cursor-pointer transition ${
                  checked
                    ? "border-indigo-500/70 bg-indigo-500/10"
                    : "border-slate-800 bg-slate-900/60 hover:border-slate-700"
                }`}
              >
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={() => toggle(acct.id)}
                  className="h-4 w-4 rounded border-slate-600 bg-slate-900 text-indigo-500"
                />
                {acct.thumbnail_url ? (
                  <img src={acct.thumbnail_url} alt="" className="h-7 w-7 rounded-full object-cover" />
                ) : (
                  <div className="h-7 w-7 rounded-full bg-slate-800 flex items-center justify-center text-xs font-bold">
                    {acct.channel_title.slice(0, 1).toUpperCase()}
                  </div>
                )}
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium text-slate-100 truncate">{acct.channel_title}</div>
                  <div className="text-[11px] text-slate-400 truncate">{acct.channel_id}</div>
                </div>
                <StatusBadge status={acct.status} />
              </label>
            );
          })}
        </div>
      )}
    </div>
  );
};
