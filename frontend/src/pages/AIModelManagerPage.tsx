import React, { useEffect, useState } from "react";
import { CheckCircle2, Cpu, KeyRound, Plus, Trash2, Zap } from "lucide-react";
import { api } from "../services/api";
import { AIProviderInfo } from "../types/studio";
import { StatusBadge } from "../components/StatusBadge";

export const AIModelManagerPage: React.FC = () => {
  const [providers, setProviders] = useState<AIProviderInfo[]>([]);
  const [policy, setPolicy] = useState<any>({
    auto_select: true,
    manual_model_id: "",
    preferred_provider: "",
    fallback_provider: "",
    daily_spend_limit_usd: 5,
    monthly_spend_limit_usd: 50,
    max_rpm: 30,
    disable_expensive_models: false,
  });
  const [spend, setSpend] = useState({ daily_usd: 0, monthly_usd: 0 });
  const [usage, setUsage] = useState<any[]>([]);

  // New provider form
  const [ptype, setPtype] = useState("gemini");
  const [nickname, setNickname] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [rpmLimit, setRpmLimit] = useState(30);

  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    try {
      const res = await api.get<any>("/api/ai/providers");
      setProviders(res.providers);
      setPolicy(res.policy);
      setSpend(res.spend);
      setUsage(res.recent_usage);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const addProvider = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    try {
      await api.post("/api/ai/providers", {
        provider: ptype,
        nickname: nickname || `${ptype} Key`,
        api_key: apiKey,
        base_url: baseUrl || null,
        rpm_limit: rpmLimit,
      });
      setApiKey("");
      setNickname("");
      setBaseUrl("");
      setMsg("AI provider credential saved securely. Complete API keys are never displayed again.");
      await load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const testProvider = async (id: string) => {
    setErr(null);
    setMsg(null);
    try {
      const res = await api.post<any>(`/api/ai/providers/${id}/test`);
      setMsg(`Connection OK (${res.provider} / ${res.model_identifier}) in ${res.latency_ms}ms.`);
      await load();
    } catch (e: any) {
      setErr(e.message);
      await load();
    }
  };

  const savePolicy = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.put("/api/ai/policy", policy);
    setMsg("Saved AI Model Router policy and spending caps.");
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">AI Model Manager & Intelligent Router</h1>
        <p className="text-sm text-slate-400">
          Configure multiple AI providers (Gemini, OpenAI, Anthropic, Ollama, OpenAI-compatible). Keys are stored in Windows Credential Manager / DPAPI vault. Manual uploads still work if no AI key is configured.
        </p>
      </div>

      {msg && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-200">{msg}</div>}
      {err && <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">{err}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Add Provider Credential */}
        <form onSubmit={addProvider} className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <div className="text-sm font-semibold text-white flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-indigo-400" /> Add AI API Credential
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
            <select
              value={ptype}
              onChange={(e) => setPtype(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-200"
            >
              <option value="gemini">Google Gemini</option>
              <option value="openai">OpenAI</option>
              <option value="anthropic">Anthropic</option>
              <option value="freellmapi">FreeLLMAPI (Unified Router)</option>
              <option value="ollama">Local Ollama</option>
              <option value="openai_compatible">OpenAI-Compatible Endpoint</option>
            </select>
            <input
              type="text"
              value={nickname}
              onChange={(e) => setNickname(e.target.value)}
              placeholder="Key Nickname (e.g. Primary Gemini)"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-200"
            />
          </div>
          <input
            type="password"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            placeholder={ptype === "ollama" ? "Optional for local Ollama" : "Paste API Key (never shown again)"}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
          />
          <div className="grid grid-cols-2 gap-2 text-xs">
            <input
              type="text"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              placeholder={
                ptype === "freellmapi"
                  ? "http://127.0.0.1:31415/v1"
                  : ptype === "ollama"
                  ? "http://127.0.0.1:11434"
                  : "Custom Base URL (optional)"
              }
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-200"
            />
            <input
              type="number"
              value={rpmLimit}
              onChange={(e) => setRpmLimit(Number(e.target.value))}
              placeholder="RPM Limit"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-200"
            />
          </div>
          <button type="submit" className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white">
            <Plus className="h-3.5 w-3.5" /> Save Credential
          </button>
        </form>

        {/* Router Policy & Spend Controls */}
        <form onSubmit={savePolicy} className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-sm font-semibold text-white flex items-center gap-2">
              <Cpu className="h-4 w-4 text-emerald-400" /> Model Router & Spending Caps
            </span>
            <span className="text-xs text-slate-400">
              Spend: ${spend.daily_usd.toFixed(4)}/day • ${spend.monthly_usd.toFixed(4)}/mo
            </span>
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <label className="inline-flex items-center gap-2 text-slate-200">
              <input
                type="checkbox"
                checked={policy.auto_select}
                onChange={(e) => setPolicy({ ...policy, auto_select: e.target.checked })}
              />
              Automatic Task Selection
            </label>
            <label className="inline-flex items-center gap-2 text-slate-200">
              <input
                type="checkbox"
                checked={policy.disable_expensive_models}
                onChange={(e) => setPolicy({ ...policy, disable_expensive_models: e.target.checked })}
              />
              Disable Expensive Models
            </label>
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <div>
              <label className="text-slate-400">Preferred Provider</label>
              <select
                value={policy.preferred_provider || ""}
                onChange={(e) => setPolicy({ ...policy, preferred_provider: e.target.value || null })}
                className="w-full mt-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
              >
                <option value="">Auto</option>
                <option value="freellmapi">FreeLLMAPI (Unified Router)</option>
                <option value="gemini">Gemini</option>
                <option value="openai">OpenAI</option>
                <option value="anthropic">Anthropic</option>
                <option value="ollama">Ollama</option>
              </select>
            </div>
            <div>
              <label className="text-slate-400">Fallback Provider</label>
              <select
                value={policy.fallback_provider || ""}
                onChange={(e) => setPolicy({ ...policy, fallback_provider: e.target.value || null })}
                className="w-full mt-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
              >
                <option value="">Auto</option>
                <option value="freellmapi">FreeLLMAPI (Unified Router)</option>
                <option value="gemini">Gemini</option>
                <option value="openai">OpenAI</option>
                <option value="anthropic">Anthropic</option>
                <option value="ollama">Ollama</option>
              </select>
            </div>
            <div>
              <label className="text-slate-400">Daily Spend Limit ($)</label>
              <input
                type="number"
                step="0.5"
                value={policy.daily_spend_limit_usd}
                onChange={(e) => setPolicy({ ...policy, daily_spend_limit_usd: Number(e.target.value) })}
                className="w-full mt-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
              />
            </div>
            <div>
              <label className="text-slate-400">Monthly Spend Limit ($)</label>
              <input
                type="number"
                step="1"
                value={policy.monthly_spend_limit_usd}
                onChange={(e) => setPolicy({ ...policy, monthly_spend_limit_usd: Number(e.target.value) })}
                className="w-full mt-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
              />
            </div>
          </div>
          <button type="submit" className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-semibold text-white">
            Save Router Policy
          </button>
        </form>
      </div>

      {/* Configured Providers & Models */}
      <div className="space-y-3">
        {providers.map((p) => (
          <div key={p.id} className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-white">{p.nickname}</span>
                  <span className="text-xs uppercase px-2 py-0.5 rounded bg-slate-800 text-slate-300">{p.provider}</span>
                  <span className="text-xs font-mono text-slate-400">{p.masked_key}</span>
                </div>
                {p.last_error && <div className="text-xs text-rose-300 mt-1">{p.last_error}</div>}
              </div>
              <div className="flex items-center gap-2">
                <StatusBadge status={p.enabled ? "active" : "paused"} label={p.enabled ? "Enabled" : "Disabled"} />
                <button
                  onClick={() => testProvider(p.id)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-indigo-500/40 bg-indigo-500/10 text-xs text-indigo-200"
                >
                  <Zap className="h-3.5 w-3.5" /> Test Connection
                </button>
                <button
                  onClick={async () => {
                    await api.patch(`/api/ai/providers/${p.id}`, { enabled: !p.enabled });
                    load();
                  }}
                  className="px-2.5 py-1.5 rounded border border-slate-700 text-xs text-slate-300"
                >
                  {p.enabled ? "Disable" : "Enable"}
                </button>
                <button
                  onClick={async () => {
                    await api.delete(`/api/ai/providers/${p.id}`);
                    load();
                  }}
                  className="p-1.5 rounded border border-rose-500/40 text-rose-300"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 text-xs">
              {p.models.map((m) => (
                <div key={m.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 space-y-1">
                  <div className="flex justify-between font-medium text-slate-200">
                    <span>{m.display_name}</span>
                    {m.is_expensive && <span className="text-[10px] text-amber-300">Expensive</span>}
                  </div>
                  <div className="text-[11px] text-slate-500">{m.model_identifier}</div>
                  <div className="text-[11px] text-slate-400">
                    Caps: {m.capabilities.join(", ")} • ${m.input_cost_per_1m}/{m.output_cost_per_1m} per 1M
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>

      {/* Recent AI Usage & Fallbacks */}
      {usage.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-[#0e1525] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Recent AI Usage & Fallback Audit</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2">Model</th>
                  <th className="py-2">Task</th>
                  <th className="py-2">Tokens</th>
                  <th className="py-2">Cost</th>
                  <th className="py-2">Latency</th>
                  <th className="py-2">Fallback</th>
                  <th className="py-2">Result</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {usage.map((u) => (
                  <tr key={u.id}>
                    <td className="py-2 font-mono text-slate-200">{u.model_identifier}</td>
                    <td className="py-2 text-slate-300">{u.task_type}</td>
                    <td className="py-2 text-slate-400">{u.prompt_tokens + u.completion_tokens}</td>
                    <td className="py-2 text-slate-300">${u.estimated_cost_usd.toFixed(5)}</td>
                    <td className="py-2 text-slate-400">{u.latency_ms}ms</td>
                    <td className="py-2">{u.fallback_used ? "Yes" : "No"}</td>
                    <td className="py-2">
                      {u.success ? (
                        <span className="text-emerald-400 inline-flex items-center gap-1"><CheckCircle2 className="h-3 w-3" /> OK</span>
                      ) : (
                        <span className="text-rose-400">{u.error_message?.slice(0, 60)}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
