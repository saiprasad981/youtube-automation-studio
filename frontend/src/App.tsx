import React, { useEffect, useState } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Lock } from "lucide-react";
import { api } from "./services/api";
import { StudioLayout } from "./layouts/StudioLayout";
import { DashboardPage } from "./pages/DashboardPage";
import { AccountsPage } from "./pages/AccountsPage";
import { VideoLibraryPage } from "./pages/VideoLibraryPage";
import { MetadataEditorPage } from "./pages/MetadataEditorPage";
import { UploadQueuePage } from "./pages/UploadQueuePage";
import { SchedulerPage } from "./pages/SchedulerPage";
import { ContentRewardsPage } from "./pages/ContentRewardsPage";
import { AIModelManagerPage } from "./pages/AIModelManagerPage";
import { UploadHistoryPage } from "./pages/UploadHistoryPage";
import { SubmissionHistoryPage } from "./pages/SubmissionHistoryPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { SettingsPage } from "./pages/SettingsPage";

export const App: React.FC = () => {
  const [authRequired, setAuthRequired] = useState(false);
  const [checked, setChecked] = useState(false);
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState<string | null>(null);

  const checkAuth = async () => {
    try {
      const status = await api.get<{ auth_enabled: boolean }>("/api/auth/status");
      if (status.auth_enabled) {
        try {
          await api.get("/api/dashboard");
          setAuthRequired(false);
        } catch {
          setAuthRequired(true);
        }
      } else {
        setAuthRequired(false);
      }
    } catch {
      setAuthRequired(false);
    } finally {
      setChecked(true);
    }
  };

  useEffect(() => {
    checkAuth();
  }, []);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError(null);
    try {
      await api.post("/api/auth/login", { username, password });
      setAuthRequired(false);
    } catch (err: any) {
      setLoginError(err.message);
    }
  };

  if (!checked) {
    return <div className="min-h-screen bg-[#090d16] flex items-center justify-center text-slate-400">Starting Studio...</div>;
  }

  if (authRequired) {
    return (
      <div className="min-h-screen bg-[#090d16] flex items-center justify-center p-4">
        <form onSubmit={handleLogin} className="w-full max-w-sm rounded-2xl border border-slate-800 bg-[#0e1525] p-6 space-y-4">
          <div className="flex items-center gap-2 text-white font-semibold">
            <Lock className="h-5 w-5 text-indigo-400" />
            <span>YouTube Automation Studio</span>
          </div>
          {loginError && <div className="text-xs text-rose-300 bg-rose-500/10 border border-rose-500/30 rounded p-2">{loginError}</div>}
          <input
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="Username"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
          <button type="submit" className="w-full py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-sm font-semibold text-white">
            Unlock Studio
          </button>
        </form>
      </div>
    );
  }

  return (
    <BrowserRouter>
      <Routes>
        <Route element={<StudioLayout />}>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/accounts" element={<AccountsPage />} />
          <Route path="/library" element={<VideoLibraryPage />} />
          <Route path="/editor" element={<MetadataEditorPage />} />
          <Route path="/upload-queue" element={<UploadQueuePage />} />
          <Route path="/scheduler" element={<SchedulerPage />} />
          <Route path="/content-rewards" element={<ContentRewardsPage />} />
          <Route path="/ai-models" element={<AIModelManagerPage />} />
          <Route path="/upload-history" element={<UploadHistoryPage />} />
          <Route path="/submission-history" element={<SubmissionHistoryPage />} />
          <Route path="/notifications" element={<NotificationsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
};
export default App;
