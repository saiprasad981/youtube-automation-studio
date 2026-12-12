import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Award,
  CopyCheck,
  Edit3,
  FolderSearch,
  Sparkles,
  Upload,
  UploadCloud,
} from "lucide-react";
import { api, formatBytes, formatDuration } from "../services/api";
import { Campaign, VideoItem, YouTubeAccount } from "../types/studio";
import { ChannelSelector } from "../components/ChannelSelector";
import { BulkUploadConfirmModal } from "../components/BulkUploadConfirmModal";
import { StatusBadge } from "../components/StatusBadge";

export const VideoLibraryPage: React.FC = () => {
  const navigate = useNavigate();
  const [videos, setVideos] = useState<VideoItem[]>([]);
  const [accounts, setAccounts] = useState<YouTubeAccount[]>([]);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [folderPath, setFolderPath] = useState("");
  const [recursive, setRecursive] = useState(true);
  const [allowDuplicates, setAllowDuplicates] = useState(false);
  const [search, setSearch] = useState("");
  const [selectedVideoIds, setSelectedVideoIds] = useState<string[]>([]);
  const [selectedAccountIds, setSelectedAccountIds] = useState<string[]>([]);
  const [selectedCampaignId, setSelectedCampaignId] = useState("");
  const [scanResult, setScanResult] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [dryRun, setDryRun] = useState(true);

  const loadAll = async () => {
    try {
      const [vRes, aRes, cRes] = await Promise.all([
        api.get<{ videos: VideoItem[] }>(`/api/videos${search ? `?search=${encodeURIComponent(search)}` : ""}`),
        api.get<{ accounts: YouTubeAccount[] }>("/api/accounts"),
        api.get<{ campaigns: Campaign[] }>("/api/rewards/campaigns"),
      ]);
      setVideos(vRes.videos);
      setAccounts(aRes.accounts);
      setCampaigns(cRes.campaigns);
    } catch (err: any) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadAll();
  }, [search]);

  const handleScanFolder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!folderPath.trim()) return;
    setBusy(true);
    setError(null);
    setScanResult(null);
    try {
      const res = await api.post<any>("/api/videos/scan-folder", {
        folder_path: folderPath.trim(),
        recursive,
        allow_duplicates: allowDuplicates,
      });
      setScanResult(
        `Scanned ${res.total_scanned} files: imported ${res.imported_count}, skipped ${res.duplicate_skipped_count} duplicate(s), ${res.already_exists_count} already in library.`
      );
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDropFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const fd = new FormData();
      Array.from(fileList).forEach((f) => fd.append("files", f));
      const res = await api.post<any>(`/api/videos/upload-drop?allow_duplicates=${allowDuplicates}`, fd);
      setScanResult(
        `Imported ${res.imported_count} file(s), skipped ${res.duplicate_skipped_count} duplicate(s).`
      );
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const toggleSelect = (id: string) => {
    setSelectedVideoIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const selectAll = () => {
    if (selectedVideoIds.length === videos.length) setSelectedVideoIds([]);
    else setSelectedVideoIds(videos.map((v) => v.id));
  };

  const handleBulkAI = async () => {
    if (selectedVideoIds.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.post<{ queued_count: number }>("/api/ai/generate-bulk", {
        video_ids: selectedVideoIds,
      });
      setScanResult(`Queued AI metadata generation for ${res.queued_count} video(s).`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleAssignCampaign = async () => {
    if (!selectedCampaignId || selectedVideoIds.length === 0 || selectedAccountIds.length === 0) {
      setError("Select at least one video, one YouTube channel, and a campaign.");
      return;
    }
    setError(null);
    try {
      const res = await api.post<{ assigned_count: number }>("/api/rewards/assign", {
        video_ids: selectedVideoIds,
        account_ids: selectedAccountIds,
        campaign_id: selectedCampaignId,
      });
      setScanResult(`Assigned ${res.assigned_count} video-channel campaign link(s).`);
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleConfirmUpload = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await api.post<{ created_job_ids: string[]; skipped: any[] }>("/api/uploads/enqueue", {
        video_ids: selectedVideoIds,
        account_ids: selectedAccountIds,
        dry_run: dryRun,
      });
      setConfirmOpen(false);
      setScanResult(
        `Queued ${res.created_job_ids.length} upload job(s).` +
          (res.skipped.length ? ` Skipped ${res.skipped.length} duplicate/invalid job(s).` : "")
      );
      navigate("/upload-queue");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const selectedVideos = videos.filter((v) => selectedVideoIds.includes(v.id));
  const selectedAccounts = accounts.filter((a) => selectedAccountIds.includes(a.id));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Video Library</h1>
        <p className="text-sm text-slate-400">
          Scan local folders recursively, drag & drop videos, detect SHA-256 duplicates, and assign videos to YouTube channels and Content Rewards campaigns. Original files are never altered or auto-deleted.
        </p>
      </div>

      {/* Folder Scanner & Drag/Drop */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <form onSubmit={handleScanFolder} className="lg:col-span-2 rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <div className="text-sm font-semibold text-white flex items-center gap-2">
            <FolderSearch className="h-4 w-4 text-indigo-400" />
            Import from Local Folder
          </div>
          <div className="flex flex-col sm:flex-row gap-2">
            <input
              type="text"
              value={folderPath}
              onChange={(e) => setFolderPath(e.target.value)}
              placeholder="e.g. C:\Users\LENOVO\Videos\ShortsBatch"
              className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder-slate-500"
            />
            <button
              type="submit"
              disabled={busy}
              className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-sm font-medium text-white shrink-0"
            >
              {busy ? "Scanning..." : "Scan Folder"}
            </button>
          </div>
          <div className="flex flex-wrap gap-4 text-xs text-slate-300">
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={recursive} onChange={(e) => setRecursive(e.target.checked)} />
              Scan subfolders recursively
            </label>
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={allowDuplicates} onChange={(e) => setAllowDuplicates(e.target.checked)} />
              Import SHA-256 duplicates anyway
            </label>
          </div>
        </form>

        <label
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            handleDropFiles(e.dataTransfer.files);
          }}
          className="rounded-xl border border-dashed border-slate-700 hover:border-indigo-500 bg-[#0e1525] p-5 flex flex-col items-center justify-center text-center cursor-pointer transition"
        >
          <Upload className="h-6 w-6 text-indigo-400 mb-2" />
          <span className="text-sm font-medium text-slate-200">Drag & Drop or Select Videos</span>
          <span className="text-xs text-slate-500 mt-1">MP4, MOV, MKV, AVI, WEBM</span>
          <input
            type="file"
            multiple
            accept="video/*,.mp4,.mov,.mkv,.avi,.webm"
            className="hidden"
            onChange={(e) => handleDropFiles(e.target.files)}
          />
        </label>
      </div>

      {scanResult && (
        <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-200">
          {scanResult}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">
          {error}
        </div>
      )}

      {/* Channel & Campaign Assignment Bar */}
      <div className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-4">
        <ChannelSelector
          accounts={accounts}
          selectedIds={selectedAccountIds}
          onChange={setSelectedAccountIds}
          title="Select Target Channels for Selected Videos"
        />

        <div className="flex flex-wrap items-center gap-3 pt-2 border-t border-slate-800">
          <span className="text-xs text-slate-400">
            Selected: <strong className="text-white">{selectedVideoIds.length}</strong> video(s)
          </span>

          <button
            type="button"
            disabled={selectedVideoIds.length === 0 || busy}
            onClick={handleBulkAI}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-violet-500/40 bg-violet-500/10 hover:bg-violet-500/20 disabled:opacity-40 text-xs font-medium text-violet-200"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Bulk AI Metadata
          </button>

          <div className="flex items-center gap-2">
            <select
              value={selectedCampaignId}
              onChange={(e) => setSelectedCampaignId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200"
            >
              <option value="">-- Assign Campaign --</option>
              {campaigns.map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
            <button
              type="button"
              onClick={handleAssignCampaign}
              disabled={selectedVideoIds.length === 0 || selectedAccountIds.length === 0 || !selectedCampaignId}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 hover:bg-amber-500/20 disabled:opacity-40 text-xs font-medium text-amber-200"
            >
              <Award className="h-3.5 w-3.5" />
              Assign Campaign
            </button>
          </div>

          <button
            type="button"
            disabled={selectedVideoIds.length === 0 || selectedAccountIds.length === 0}
            onClick={() => setConfirmOpen(true)}
            className="ml-auto inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 text-xs font-semibold text-white"
          >
            <UploadCloud className="h-4 w-4" />
            Queue Selected Uploads
          </button>
        </div>
      </div>

      {/* Video Table */}
      <div className="rounded-xl border border-slate-800 bg-[#0e1525] overflow-hidden">
        <div className="p-4 border-b border-slate-800 flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={selectAll}
            className="inline-flex items-center gap-1.5 text-xs text-slate-300 hover:text-white"
          >
            <CopyCheck className="h-4 w-4" />
            {selectedVideoIds.length === videos.length && videos.length > 0 ? "Deselect All" : `Select All (${videos.length})`}
          </button>
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter by filename..."
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-200 w-64"
          />
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950/70 text-slate-400 uppercase tracking-wider">
              <tr>
                <th className="p-3 w-10"></th>
                <th className="p-3">Video</th>
                <th className="p-3">Specs</th>
                <th className="p-3">Size / Duration</th>
                <th className="p-3">Status</th>
                <th className="p-3">Campaigns</th>
                <th className="p-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {videos.length === 0 ? (
                <tr>
                  <td colSpan={7} className="p-8 text-center text-slate-500">
                    No videos in library. Scan a folder or drag-and-drop video files above.
                  </td>
                </tr>
              ) : (
                videos.map((v) => {
                  const checked = selectedVideoIds.includes(v.id);
                  return (
                    <tr key={v.id} className="hover:bg-slate-900/50">
                      <td className="p-3">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleSelect(v.id)}
                          className="h-4 w-4 rounded border-slate-600 bg-slate-900"
                        />
                      </td>
                      <td className="p-3">
                        <div className="flex items-center gap-3">
                          <img
                            src={`/api/videos/${v.id}/thumbnail`}
                            onError={(e) => ((e.currentTarget as HTMLImageElement).style.display = "none")}
                            alt=""
                            className="h-10 w-16 rounded object-cover bg-slate-800 shrink-0"
                          />
                          <div className="min-w-0 max-w-xs">
                            <div className="font-medium text-slate-100 truncate">
                              {v.metadata?.title || v.filename}
                            </div>
                            <div className="text-[11px] text-slate-500 truncate">{v.filename}</div>
                            {v.is_duplicate && (
                              <span className="text-[10px] text-amber-300 font-semibold">SHA-256 Duplicate</span>
                            )}
                          </div>
                        </div>
                      </td>
                      <td className="p-3 text-slate-300">
                        <div>{v.width && v.height ? `${v.width}x${v.height}` : "—"} ({v.aspect_ratio || "?"})</div>
                        <div className="text-slate-500">{v.video_codec || "?"} / {v.audio_codec || "?"} @ {v.fps || "?"}fps</div>
                      </td>
                      <td className="p-3 text-slate-300">
                        <div>{formatBytes(v.file_size)}</div>
                        <div className="text-slate-500">{formatDuration(v.duration_seconds)}</div>
                      </td>
                      <td className="p-3">
                        <StatusBadge status={v.status} />
                      </td>
                      <td className="p-3 text-slate-400">
                        {v.campaign_assignments?.length || 0} assigned
                      </td>
                      <td className="p-3 text-right">
                        <button
                          onClick={() => navigate(`/editor?videoId=${v.id}`)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-700 hover:bg-slate-800 text-slate-200"
                        >
                          <Edit3 className="h-3.5 w-3.5" />
                          Edit
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      <BulkUploadConfirmModal
        open={confirmOpen}
        videos={selectedVideos}
        accounts={selectedAccounts}
        dryRun={dryRun}
        onToggleDryRun={setDryRun}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={handleConfirmUpload}
        submitting={busy}
      />
    </div>
  );
};
