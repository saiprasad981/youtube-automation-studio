import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Check,
  Copy,
  Eye,
  ImagePlus,
  Info,
  RotateCcw,
  Save,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api } from "../services/api";
import { VideoItem, YouTubeAccount } from "../types/studio";

const CATEGORIES = [
  { id: "1", name: "Film & Animation" },
  { id: "2", name: "Autos & Vehicles" },
  { id: "10", name: "Music" },
  { id: "15", name: "Pets & Animals" },
  { id: "17", name: "Sports" },
  { id: "20", name: "Gaming" },
  { id: "22", name: "People & Blogs" },
  { id: "23", name: "Comedy" },
  { id: "24", name: "Entertainment" },
  { id: "25", name: "News & Politics" },
  { id: "26", name: "Howto & Style" },
  { id: "27", name: "Education" },
  { id: "28", name: "Science & Technology" },
];

export const MetadataEditorPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const [videos, setVideos] = useState<VideoItem[]>([]);
  const [accounts, setAccounts] = useState<YouTubeAccount[]>([]);
  const [selectedVideoId, setSelectedVideoId] = useState(searchParams.get("videoId") || "");
  const [accountOverrideId, setAccountOverrideId] = useState<string>("");
  const [playlists, setPlaylists] = useState<{ id: string; title: string }[]>([]);
  const [video, setVideo] = useState<VideoItem | null>(null);

  // Editable fields
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [tagsText, setTagsText] = useState("");
  const [categoryId, setCategoryId] = useState("22");
  const [defaultLanguage, setDefaultLanguage] = useState("en");
  const [privacyStatus, setPrivacyStatus] = useState<"public" | "private" | "unlisted">("private");
  const [publishAtLocal, setPublishAtLocal] = useState("");
  const [timezone, setTimezone] = useState("Asia/Kolkata");
  const [madeForKids, setMadeForKids] = useState(false);
  const [ageRestricted, setAgeRestricted] = useState(false);
  const [playlistId, setPlaylistId] = useState("");
  const [license, setLicense] = useState<"youtube" | "creativeCommon">("youtube");
  const [embeddable, setEmbeddable] = useState(true);
  const [commentStatus, setCommentStatus] = useState("allow_all");
  const [paidPromo, setPaidPromo] = useState(false);
  const [syntheticMedia, setSyntheticMedia] = useState(false);
  const [recordingDate, setRecordingDate] = useState("");
  const [thumbNonce, setThumbNonce] = useState(0);

  // AI Panel
  const [aiSuggestions, setAiSuggestions] = useState<Record<string, any> | null>(null);
  const [writingStyle, setWritingStyle] = useState("informative");
  const [customInstr, setCustomInstr] = useState("");
  const [analyzeVideo, setAnalyzeVideo] = useState(false);
  const [aiBusy, setAiBusy] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [copyTargets, setCopyTargets] = useState<string[]>([]);

  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    const init = async () => {
      const [vRes, aRes] = await Promise.all([
        api.get<{ videos: VideoItem[] }>("/api/videos"),
        api.get<{ accounts: YouTubeAccount[] }>("/api/accounts"),
      ]);
      setVideos(vRes.videos);
      setAccounts(aRes.accounts);
      if (!selectedVideoId && vRes.videos.length > 0) {
        setSelectedVideoId(vRes.videos[0].id);
      }
    };
    init();
  }, []);

  const populateForm = (v: VideoItem, acctId: string) => {
    const m = (acctId && (v as any).account_metadata) || v.metadata;
    setTitle(m?.title || v.filename.replace(/\.[^.]+$/, ""));
    setDescription(m?.description || "");
    setTagsText((m?.tags || []).join(", "));
    setCategoryId(m?.category_id || "22");
    setDefaultLanguage(m?.default_language || "en");
    setPrivacyStatus(m?.privacy_status || "private");
    setPublishAtLocal(m?.publish_at ? m.publish_at.slice(0, 16) : "");
    setTimezone(m?.timezone || "Asia/Kolkata");
    setMadeForKids(Boolean(m?.made_for_kids));
    setAgeRestricted(Boolean(m?.age_restricted));
    setPlaylistId(m?.playlist_id || "");
    setLicense(m?.license || "youtube");
    setEmbeddable(m?.embeddable ?? true);
    setCommentStatus(m?.comment_status || "allow_all");
    setPaidPromo(Boolean(m?.paid_product_placement));
    setSyntheticMedia(Boolean(m?.contains_synthetic_media));
    setRecordingDate(m?.recording_date || "");
    setAiSuggestions(m?.ai_suggestions || null);
  };

  const loadVideo = async (vidId: string, acctId: string) => {
    if (!vidId) return;
    try {
      const url = acctId ? `/api/videos/${vidId}?account_id=${acctId}` : `/api/videos/${vidId}`;
      const v = await api.get<VideoItem>(url);
      setVideo(v);
      populateForm(v, acctId);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  useEffect(() => {
    if (selectedVideoId) {
      setSearchParams({ videoId: selectedVideoId });
      loadVideo(selectedVideoId, accountOverrideId);
    }
  }, [selectedVideoId, accountOverrideId]);

  useEffect(() => {
    if (!accountOverrideId) {
      setPlaylists([]);
      return;
    }
    api
      .get<{ playlists: { id: string; title: string }[] }>(`/api/accounts/${accountOverrideId}/playlists`)
      .then((r) => setPlaylists(r.playlists))
      .catch(() => setPlaylists([]));
  }, [accountOverrideId]);

  const handleSave = async (isDraft: boolean) => {
    if (!selectedVideoId) return;
    setErr(null);
    setMsg(null);
    try {
      const tags = tagsText
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean);
      await api.put(`/api/videos/${selectedVideoId}/metadata`, {
        account_id: accountOverrideId || null,
        title,
        description,
        tags,
        category_id: categoryId,
        default_language: defaultLanguage,
        default_audio_language: defaultLanguage,
        privacy_status: publishAtLocal ? "private" : privacyStatus,
        publish_at: publishAtLocal ? new Date(publishAtLocal).toISOString() : null,
        timezone,
        made_for_kids: madeForKids,
        age_restricted: ageRestricted,
        playlist_id: playlistId || null,
        license,
        embeddable,
        comment_status: commentStatus,
        paid_product_placement: paidPromo,
        contains_synthetic_media: syntheticMedia,
        recording_date: recordingDate || null,
        is_draft: isDraft,
        ai_approved: aiSuggestions ? true : undefined,
      });
      setMsg(isDraft ? "Saved draft metadata." : "Saved changes and marked ready.");
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleThumbnailUpload = async (file: File | null, autoOptimize: boolean) => {
    if (!file || !selectedVideoId) return;
    setErr(null);
    setMsg(null);
    const fd = new FormData();
    fd.append("file", file);
    try {
      const q = new URLSearchParams({ auto_optimize: String(autoOptimize) });
      if (accountOverrideId) q.set("account_id", accountOverrideId);
      const res = await api.post<any>(`/api/videos/${selectedVideoId}/thumbnail?${q.toString()}`, fd);
      setThumbNonce((n) => n + 1);
      const warns = res.validation?.warnings || [];
      setMsg(`Thumbnail saved (${res.validation.width}x${res.validation.height}).` + (warns.length ? ` Warnings: ${warns.join(" ")}` : ""));
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleRemoveThumbnail = async () => {
    if (!selectedVideoId) return;
    await api.delete(`/api/videos/${selectedVideoId}/thumbnail${accountOverrideId ? `?account_id=${accountOverrideId}` : ""}`);
    setThumbNonce((n) => n + 1);
    setMsg("Custom thumbnail removed.");
  };

  const handleGenerateAI = async (targetField?: string) => {
    if (!selectedVideoId) return;
    setAiBusy(true);
    setErr(null);
    try {
      const res = await api.post<any>(`/api/ai/generate/${selectedVideoId}`, {
        analyze_video_content: analyzeVideo,
        writing_style: writingStyle,
        custom_instructions: customInstr,
        target_field: targetField || null,
        account_id: accountOverrideId || null,
      });
      setAiSuggestions(res.suggestions);
      setMsg(`Generated metadata using ${res.model_used.provider} (${res.model_used.model_identifier}). Review & apply before saving.`);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setAiBusy(false);
    }
  };

  const handleCopyMetadata = async () => {
    if (!selectedVideoId || copyTargets.length === 0) return;
    const res = await api.post<{ copied_to_count: number }>("/api/videos/copy-metadata", {
      source_video_id: selectedVideoId,
      target_video_ids: copyTargets,
      account_id: accountOverrideId || null,
    });
    setMsg(`Copied metadata to ${res.copied_to_count} video(s).`);
    setCopyTargets([]);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Metadata Editor</h1>
          <p className="text-sm text-slate-400">
            Preview video, validate thumbnails, edit YouTube publishing details, and review AI suggestions. Original video files are never modified.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <select
            value={selectedVideoId}
            onChange={(e) => setSelectedVideoId(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 max-w-xs"
          >
            {videos.map((v) => (
              <option key={v.id} value={v.id}>{v.filename}</option>
            ))}
          </select>
          <select
            value={accountOverrideId}
            onChange={(e) => setAccountOverrideId(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100"
          >
            <option value="">Default (All Channels)</option>
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>Override: {a.channel_title}</option>
            ))}
          </select>
        </div>
      </div>

      {msg && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-200">{msg}</div>}
      {err && <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">{err}</div>}

      {!video ? (
        <div className="text-slate-400">Import a video in Video Library to start editing.</div>
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
          {/* Left: Video Player + Thumbnail + AI Suggestions */}
          <div className="xl:col-span-5 space-y-5">
            <div className="rounded-xl border border-slate-800 bg-[#0e1525] p-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">Video Preview</div>
              <video
                key={video.id}
                src={`/api/videos/${video.id}/stream`}
                controls
                className="w-full rounded-lg bg-black max-h-72"
              />
              <div className="text-xs text-slate-400 flex justify-between">
                <span>{video.width}x{video.height} ({video.aspect_ratio})</span>
                <span>{video.video_codec} / {video.audio_codec}</span>
              </div>
            </div>

            {/* Thumbnail Panel */}
            <div className="rounded-xl border border-slate-800 bg-[#0e1525] p-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">Custom Thumbnail (Max 2MB, min 640px)</span>
                <button
                  type="button"
                  onClick={handleRemoveThumbnail}
                  className="text-xs text-rose-300 hover:underline inline-flex items-center gap-1"
                >
                  <Trash2 className="h-3 w-3" /> Remove
                </button>
              </div>
              <img
                src={`/api/videos/${video.id}/thumbnail?v=${thumbNonce}${accountOverrideId ? `&account_id=${accountOverrideId}` : ""}`}
                onError={(e) => ((e.currentTarget as HTMLImageElement).src = "")}
                alt="Thumbnail preview"
                className="w-full h-44 object-cover rounded-lg border border-slate-800 bg-slate-950"
              />
              <div className="flex flex-wrap gap-2">
                <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 cursor-pointer">
                  <ImagePlus className="h-3.5 w-3.5" />
                  Upload Thumbnail
                  <input
                    type="file"
                    accept="image/png,image/jpeg"
                    className="hidden"
                    onChange={(e) => handleThumbnailUpload(e.target.files?.[0] || null, false)}
                  />
                </label>
                <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-indigo-500/40 bg-indigo-500/10 hover:bg-indigo-500/20 text-xs text-indigo-200 cursor-pointer">
                  Auto-Optimize to 1280x720
                  <input
                    type="file"
                    accept="image/*"
                    className="hidden"
                    onChange={(e) => handleThumbnailUpload(e.target.files?.[0] || null, true)}
                  />
                </label>
              </div>
            </div>

            {/* AI Assistant Panel */}
            <div className="rounded-xl border border-slate-800 bg-[#0e1525] p-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-white flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-violet-400" />
                  AI Metadata Assistant
                </span>
                <button
                  type="button"
                  disabled={aiBusy}
                  onClick={() => handleGenerateAI()}
                  className="px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 disabled:opacity-50 text-xs font-medium text-white"
                >
                  {aiBusy ? "Generating..." : "Generate All"}
                </button>
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <select
                  value={writingStyle}
                  onChange={(e) => setWritingStyle(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
                >
                  <option value="informative">Informative</option>
                  <option value="concise">Concise / Punchy</option>
                  <option value="educational">Educational</option>
                  <option value="storytelling">Storytelling</option>
                  <option value="professional">Professional</option>
                </select>
                <label className="inline-flex items-center gap-2 text-slate-300 px-2">
                  <input type="checkbox" checked={analyzeVideo} onChange={(e) => setAnalyzeVideo(e.target.checked)} />
                  Analyze Video Frames
                </label>
              </div>
              <input
                type="text"
                value={customInstr}
                onChange={(e) => setCustomInstr(e.target.value)}
                placeholder="Custom AI instructions (optional)..."
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-200"
              />

              {aiSuggestions && (
                <div className="space-y-3 pt-2 border-t border-slate-800 text-xs">
                  {aiSuggestions._model_used && (
                    <div className="text-[11px] text-slate-400">
                      Model: <strong>{aiSuggestions._model_used.model_identifier}</strong> ({aiSuggestions._model_used.provider})
                    </div>
                  )}
                  <div>
                    <div className="flex justify-between font-semibold text-slate-300 mb-1">
                      <span>Title Suggestions (click to apply)</span>
                      <button onClick={() => handleGenerateAI("titles")} className="text-violet-400 hover:underline">Regenerate</button>
                    </div>
                    <div className="space-y-1">
                      {(aiSuggestions.titles || []).map((t: string, i: number) => (
                        <button
                          key={i}
                          type="button"
                          onClick={() => setTitle(t.slice(0, 100))}
                          className="w-full text-left p-2 rounded bg-slate-950 hover:bg-slate-900 border border-slate-800 text-slate-200"
                        >
                          {t}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div>
                    <div className="flex justify-between font-semibold text-slate-300 mb-1">
                      <span>Descriptions (click to apply)</span>
                      <button onClick={() => handleGenerateAI("descriptions")} className="text-violet-400 hover:underline">Regenerate</button>
                    </div>
                    <div className="space-y-1">
                      {(aiSuggestions.descriptions || []).map((d: string, i: number) => (
                        <button
                          key={i}
                          type="button"
                          onClick={() => setDescription(d)}
                          className="w-full text-left p-2 rounded bg-slate-950 hover:bg-slate-900 border border-slate-800 text-slate-300 line-clamp-2"
                        >
                          {d}
                        </button>
                      ))}
                    </div>
                  </div>

                  {aiSuggestions.tags && (
                    <div>
                      <div className="flex justify-between font-semibold text-slate-300 mb-1">
                        <span>Tags & Hashtags</span>
                        <button
                          type="button"
                          onClick={() => setTagsText((aiSuggestions.tags || []).join(", "))}
                          className="text-emerald-400 hover:underline"
                        >
                          Apply Tags
                        </button>
                      </div>
                      <div className="text-slate-400">{(aiSuggestions.tags || []).join(", ")}</div>
                      {aiSuggestions.hashtags && (
                        <div className="text-indigo-300 mt-1">{(aiSuggestions.hashtags || []).join(" ")}</div>
                      )}
                    </div>
                  )}

                  {aiSuggestions.thumbnail_text_suggestions && (
                    <div>
                      <div className="font-semibold text-slate-300">Thumbnail Text Ideas</div>
                      <div className="text-slate-400">{(aiSuggestions.thumbnail_text_suggestions || []).join(" • ")}</div>
                    </div>
                  )}

                  {aiSuggestions.pinned_comment_suggestions && (
                    <div>
                      <div className="font-semibold text-slate-300">Pinned Comment Ideas</div>
                      <div className="text-slate-400">{(aiSuggestions.pinned_comment_suggestions || []).join(" | ")}</div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>

          {/* Right: Full Metadata Form */}
          <div className="xl:col-span-7 space-y-5">
            <div className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-800">
                <h2 className="text-base font-semibold text-white">YouTube Publishing Details</h2>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => loadVideo(selectedVideoId, accountOverrideId)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-700 text-xs text-slate-300 hover:bg-slate-800"
                  >
                    <RotateCcw className="h-3.5 w-3.5" /> Reset
                  </button>
                  <button
                    type="button"
                    onClick={() => setPreviewOpen(!previewOpen)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-700 text-xs text-slate-300 hover:bg-slate-800"
                  >
                    <Eye className="h-3.5 w-3.5" /> Preview
                  </button>
                  <button
                    type="button"
                    onClick={() => handleSave(true)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-indigo-500/40 bg-indigo-500/10 text-xs text-indigo-200 hover:bg-indigo-500/20"
                  >
                    <Save className="h-3.5 w-3.5" /> Save Draft
                  </button>
                  <button
                    type="button"
                    onClick={() => handleSave(false)}
                    className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white"
                  >
                    <Check className="h-3.5 w-3.5" /> Save Changes
                  </button>
                </div>
              </div>

              {previewOpen && (
                <div className="rounded-lg border border-indigo-500/30 bg-indigo-950/20 p-4 space-y-1 text-xs">
                  <div className="font-bold text-sm text-white">{title || "(No title)"}</div>
                  <div className="text-slate-400">
                    Privacy: {publishAtLocal ? `Scheduled (${publishAtLocal} ${timezone})` : privacyStatus} • Category: {categoryId} • Language: {defaultLanguage}
                  </div>
                  <div className="text-slate-300 whitespace-pre-wrap pt-1">{description || "(No description)"}</div>
                </div>
              )}

              <div>
                <div className="flex justify-between text-xs mb-1">
                  <label className="text-slate-300 font-medium">Title</label>
                  <span className="text-slate-500">{title.length}/100</span>
                </div>
                <input
                  type="text"
                  maxLength={100}
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
              </div>

              <div>
                <label className="block text-xs text-slate-300 font-medium mb-1">Description</label>
                <textarea
                  rows={5}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                />
              </div>

              <div>
                <label className="block text-xs text-slate-300 font-medium mb-1">Tags (comma-separated)</label>
                <input
                  type="text"
                  value={tagsText}
                  onChange={(e) => setTagsText(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs text-slate-300 font-medium mb-1">Category</label>
                  <select
                    value={categoryId}
                    onChange={(e) => setCategoryId(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c.id} value={c.id}>{c.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs text-slate-300 font-medium mb-1">Language</label>
                  <input
                    type="text"
                    value={defaultLanguage}
                    onChange={(e) => setDefaultLanguage(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-300 font-medium mb-1">Visibility</label>
                  <select
                    value={privacyStatus}
                    onChange={(e) => setPrivacyStatus(e.target.value as any)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                  >
                    <option value="private">Private</option>
                    <option value="unlisted">Unlisted</option>
                    <option value="public">Public</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-slate-300 font-medium mb-1">
                    Schedule Publication (sets Private + publishAt)
                  </label>
                  <input
                    type="datetime-local"
                    value={publishAtLocal}
                    onChange={(e) => setPublishAtLocal(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-300 font-medium mb-1">Time Zone</label>
                  <input
                    type="text"
                    value={timezone}
                    onChange={(e) => setTimezone(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                  />
                </div>
              </div>

              {/* Audience & Additional API-Supported Settings */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2 border-t border-slate-800">
                <div>
                  <label className="block text-xs text-slate-300 font-medium mb-1">Playlist</label>
                  {playlists.length > 0 ? (
                    <select
                      value={playlistId}
                      onChange={(e) => setPlaylistId(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                    >
                      <option value="">None</option>
                      {playlists.map((p) => (
                        <option key={p.id} value={p.id}>{p.title}</option>
                      ))}
                    </select>
                  ) : (
                    <input
                      type="text"
                      value={playlistId}
                      onChange={(e) => setPlaylistId(e.target.value)}
                      placeholder="Playlist ID (or choose channel override)"
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                    />
                  )}
                </div>
                <div>
                  <label className="block text-xs text-slate-300 font-medium mb-1">License</label>
                  <select
                    value={license}
                    onChange={(e) => setLicense(e.target.value as any)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                  >
                    <option value="youtube">Standard YouTube License</option>
                    <option value="creativeCommon">Creative Commons - Attribution</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-slate-300 font-medium mb-1">Recording Date</label>
                  <input
                    type="date"
                    value={recordingDate}
                    onChange={(e) => setRecordingDate(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-300 font-medium mb-1">
                    Comments Setting <span className="text-[10px] text-amber-300">(Channel default / Studio)</span>
                  </label>
                  <select
                    value={commentStatus}
                    onChange={(e) => setCommentStatus(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                  >
                    <option value="allow_all">Allow comments (Studio default)</option>
                    <option value="hold_potentially_inappropriate">Hold for review (YouTube Studio)</option>
                    <option value="disable">Disable (YouTube Studio)</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs text-slate-200 pt-2">
                <label className="inline-flex items-center gap-2">
                  <input type="checkbox" checked={madeForKids} onChange={(e) => setMadeForKids(e.target.checked)} />
                  Made for Kids (YouTube API supported)
                </label>
                <label className="inline-flex items-center gap-2">
                  <input type="checkbox" checked={embeddable} onChange={(e) => setEmbeddable(e.target.checked)} />
                  Allow Embedding (YouTube API supported)
                </label>
                <label className="inline-flex items-center gap-2">
                  <input type="checkbox" checked={paidPromo} onChange={(e) => setPaidPromo(e.target.checked)} />
                  Paid Promotion Declaration (API supported)
                </label>
                <label className="inline-flex items-center gap-2">
                  <input type="checkbox" checked={syntheticMedia} onChange={(e) => setSyntheticMedia(e.target.checked)} />
                  Altered / Synthetic Content Disclosure (API supported)
                </label>
                <label className="inline-flex items-center gap-2 text-slate-400">
                  <input type="checkbox" checked={ageRestricted} onChange={(e) => setAgeRestricted(e.target.checked)} />
                  Age Restriction (Requires YouTube Studio confirmation)
                </label>
              </div>

              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 flex items-start gap-2 text-[11px] text-slate-400">
                <Info className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
                <span>
                  Fields marked "YouTube Studio" (like per-video comment moderation mode or age-gating) are stored locally as reminders because the official YouTube Data API v3 restricts changing them directly during `videos.insert`.
                </span>
              </div>
            </div>

            {/* Copy Metadata to Other Videos */}
            <div className="rounded-xl border border-slate-800 bg-[#0e1525] p-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-2">
                <Copy className="h-3.5 w-3.5" /> Copy Metadata to Other Videos
              </div>
              <div className="flex flex-wrap gap-2 max-h-28 overflow-y-auto">
                {videos
                  .filter((v) => v.id !== selectedVideoId)
                  .map((v) => (
                    <label key={v.id} className="inline-flex items-center gap-1.5 text-xs bg-slate-950 border border-slate-800 px-2.5 py-1 rounded cursor-pointer">
                      <input
                        type="checkbox"
                        checked={copyTargets.includes(v.id)}
                        onChange={(e) =>
                          setCopyTargets((prev) =>
                            e.target.checked ? [...prev, v.id] : prev.filter((x) => x !== v.id)
                          )
                        }
                      />
                      <span className="truncate max-w-[160px]">{v.filename}</span>
                    </label>
                  ))}
              </div>
              <button
                type="button"
                disabled={copyTargets.length === 0}
                onClick={handleCopyMetadata}
                className="px-3 py-1.5 rounded-lg border border-slate-700 hover:bg-slate-800 disabled:opacity-40 text-xs text-slate-200"
              >
                Copy to {copyTargets.length} Selected Video(s)
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
