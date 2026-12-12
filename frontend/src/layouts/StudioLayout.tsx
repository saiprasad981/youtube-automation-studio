import React, { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  LayoutDashboard,
  Users,
  Film,
  SlidersHorizontal,
  UploadCloud,
  CalendarClock,
  Award,
  Cpu,
  History,
  CheckCircle2,
  Bell,
  Settings,
  Youtube,
  Menu,
  X,
} from "lucide-react";
import { api } from "../services/api";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/accounts", label: "YouTube Accounts", icon: Users },
  { to: "/library", label: "Video Library", icon: Film },
  { to: "/editor", label: "Metadata Editor", icon: SlidersHorizontal },
  { to: "/upload-queue", label: "Upload Queue", icon: UploadCloud },
  { to: "/scheduler", label: "Scheduler", icon: CalendarClock },
  { to: "/content-rewards", label: "Content Rewards", icon: Award },
  { to: "/ai-models", label: "AI Model Manager", icon: Cpu },
  { to: "/upload-history", label: "Upload History", icon: History },
  { to: "/submission-history", label: "Submission History", icon: CheckCircle2 },
  { to: "/notifications", label: "Notifications", icon: Bell },
  { to: "/settings", label: "Settings", icon: Settings },
];

export const StudioLayout: React.FC = () => {
  const [unread, setUnread] = useState(0);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const loadNotifs = async () => {
      try {
        const res = await api.get<{ unread_count: number }>("/api/notifications?unread_only=true");
        setUnread(res.unread_count || 0);
      } catch {
        // ignore transient poll errors
      }
    };
    loadNotifs();
    const timer = setInterval(loadNotifs, 10000);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="min-h-screen flex bg-[#090d16] text-slate-100">
      {/* Mobile Header */}
      <div className="lg:hidden fixed top-0 inset-x-0 z-40 h-14 bg-slate-950/95 border-b border-slate-800 px-4 flex items-center justify-between">
        <div className="flex items-center gap-2 font-semibold text-white">
          <Youtube className="h-5 w-5 text-rose-500" />
          <span>YT Automation Studio</span>
        </div>
        <button onClick={() => setMobileOpen(!mobileOpen)} className="p-2 text-slate-300">
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {/* Sidebar */}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-30 w-64 shrink-0 bg-[#0d1320] border-r border-slate-800/80 flex flex-col transition-transform ${
          mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        }`}
      >
        <div className="h-16 px-5 border-b border-slate-800/80 flex items-center gap-3">
          <div className="h-9 w-9 rounded-xl bg-rose-500/15 border border-rose-500/30 flex items-center justify-center">
            <Youtube className="h-5 w-5 text-rose-400" />
          </div>
          <div>
            <div className="text-sm font-bold text-white leading-tight">YouTube Automation</div>
            <div className="text-[11px] text-slate-400">Multi-Channel & Rewards</div>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto p-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                    isActive
                      ? "bg-indigo-600/20 text-indigo-300 border border-indigo-500/30"
                      : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/60"
                  }`
                }
              >
                <span className="flex items-center gap-3">
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </span>
                {item.to === "/notifications" && unread > 0 && (
                  <span className="px-2 py-0.5 text-[11px] rounded-full bg-rose-500 text-white font-semibold">
                    {unread}
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>

        <div className="p-3 border-t border-slate-800/80 text-[11px] text-slate-500 flex items-center justify-between">
          <span>Local-First Engine</span>
          <span className="inline-flex items-center gap-1.5 text-emerald-400">
            <span className="h-2 w-2 rounded-full bg-emerald-400" />
            Active
          </span>
        </div>
      </aside>

      {/* Main content */}
      <main className="flex-1 min-w-0 pt-14 lg:pt-0">
        <div className="max-w-7xl mx-auto p-4 sm:p-6 lg:p-8">
          <Outlet />
        </div>
      </main>
    </div>
  );
};
