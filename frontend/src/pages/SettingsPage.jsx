import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Cpu, RefreshCw, XCircle } from "lucide-react";
import { api } from "../lib/api";
import { cn } from "../lib/utils";
import { useToast } from "../components/Toast";
import { ErrorBanner, PageHeader, Skeleton, Spinner } from "../components/ui";

function Row({ label, value }) {
  return (
    <div className="flex items-center justify-between gap-4 border-b border-slate-100 py-2.5 text-sm last:border-0">
      <span className="text-slate-500">{label}</span>
      <span className="text-right font-medium text-slate-800">{value}</span>
    </div>
  );
}

function Pill({ ok, children }) {
  const Icon = ok ? CheckCircle2 : XCircle;
  return (
    <span className={cn("badge", ok ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700")}>
      <Icon className="h-3 w-3" /> {children}
    </span>
  );
}

export default function SettingsPage() {
  const toast = useToast();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [choice, setChoice] = useState("");
  const [applying, setApplying] = useState(false);

  const load = useCallback(async () => {
    setRefreshing(true);
    try {
      const d = await api.get("/settings");
      setData(d);
      setChoice((c) => c || d.ollama.llm_model);
      setError("");
    } catch (e) {
      setError(e.message);
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const apply = async () => {
    setApplying(true);
    try {
      await api.put("/settings/llm-model", { llm_model: choice });
      toast.success(`Now using ${choice} for answers and question generation.`);
      await load();
    } catch (e) {
      toast.error(e.message);
    } finally {
      setApplying(false);
    }
  };

  const ai = data?.ollama;
  const cloud = ai?.provider === "groq";
  const providerName = cloud ? "Groq" : "Ollama";
  const chatModels = (ai?.installed_models || []).filter((m) => !m.toLowerCase().includes("embed"));

  return (
    <div>
      <PageHeader
        title="Settings"
        subtitle="AI connection and model configuration."
        actions={
          <button className="btn-secondary" onClick={load} disabled={refreshing}>
            {refreshing ? <Spinner /> : <RefreshCw className="h-4 w-4" />} Refresh status
          </button>
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!data && !error && <Skeleton className="h-64" />}

      {data && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="card p-5">
            <div className="mb-3 flex items-center gap-2">
              <Cpu className="h-5 w-5 text-indigo-600" />
              <h3 className="font-semibold text-slate-900">{providerName} connection</h3>
            </div>
            <Row label="Provider" value={cloud ? "Groq (cloud, free tier)" : "Ollama (local)"} />
            <Row label="Status" value={<Pill ok={ai.running}>{ai.running ? "Connected" : "Not connected"}</Pill>} />
            <Row label={cloud ? "Service" : "Server URL"} value={ai.base_url} />
            {!cloud && <Row label="Version" value={ai.version || "—"} />}
            <Row
              label="Language model"
              value={
                <span className="flex items-center gap-2">
                  {ai.llm_model} <Pill ok={ai.llm_available}>{ai.llm_available ? "available" : "missing"}</Pill>
                </span>
              }
            />
            <Row
              label={cloud ? "Retrieval" : "Embedding model"}
              value={
                cloud ? (
                  <span className="flex items-center gap-2">
                    Keyword search <Pill ok>built in</Pill>
                  </span>
                ) : (
                  <span className="flex items-center gap-2">
                    {ai.embed_model}{" "}
                    <Pill ok={ai.embed_available}>{ai.embed_available ? "installed" : "missing"}</Pill>
                  </span>
                )
              }
            />
            {ai.error && <p className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-800">{ai.error}</p>}
          </div>

          <div className="card p-5">
            <h3 className="mb-3 font-semibold text-slate-900">Model configuration</h3>
            <label className="label">Language model</label>
            <div className="flex gap-2">
              <select className="input" value={choice} onChange={(e) => setChoice(e.target.value)} disabled={!ai.running}>
                {!chatModels.includes(choice) && choice && <option value={choice}>{choice}</option>}
                {chatModels.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
              <button className="btn-primary" onClick={apply} disabled={applying || !ai.running || choice === ai.llm_model}>
                {applying && <Spinner />} Apply
              </button>
            </div>
            <p className="mt-2 text-xs text-slate-400">
              {cloud ? (
                <>
                  The 8B model has the highest free daily allowance. Larger models write better answers but run out of
                  free requests sooner.
                </>
              ) : (
                <>
                  Install more models with <code className="rounded bg-slate-100 px-1">ollama pull &lt;name&gt;</code>.
                  The embedding model is set in <code className="rounded bg-slate-100 px-1">backend/.env</code>; if you
                  change it, reprocess your documents.
                </>
              )}
            </p>
            <div className="mt-4">
              {!cloud && <Row label="Context window" value={`${data.config.llm_num_ctx} tokens`} />}
              <Row label="Temperature" value={data.config.llm_temperature} />
              <Row label="Chunk size / overlap" value={`${data.config.chunk_size} / ${data.config.chunk_overlap}`} />
              <Row label="Chunks retrieved per question" value={data.config.top_k} />
              <Row label="Max upload size" value={`${data.config.max_upload_mb} MB`} />
            </div>
          </div>

          <div className="card p-5 lg:col-span-2">
            <h3 className="mb-3 font-semibold text-slate-900">Application</h3>
            <Row label="Name" value={data.app.name} />
            <Row label="Version" value={data.app.version} />
            <Row
              label="Stack"
              value={cloud ? "React · FastAPI · Groq · SQLite" : "React · FastAPI · Ollama · ChromaDB · SQLite"}
            />
            <Row
              label="Privacy"
              value={
                cloud
                  ? "Cloud demo: document text is sent to Groq to generate answers."
                  : "Runs fully on your computer. Documents never leave your machine."
              }
            />
          </div>
        </div>
      )}
    </div>
  );
}