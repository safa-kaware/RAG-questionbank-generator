import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { motion } from "framer-motion";
import { Brain, Check, Copy, Eraser, FileText, MessageSquareText, Plus, Send } from "lucide-react";
import { api } from "../lib/api";
import { useDocuments } from "../lib/hooks";
import { cn } from "../lib/utils";
import { useToast } from "../components/Toast";
import UploadZone from "../components/UploadZone";
import { EmptyState, FormattedText, PageHeader, ProgressBar, Skeleton, Spinner, StatusBadge } from "../components/ui";

const KEY = "documind_convo";

function Sources({ sources }) {
  const [open, setOpen] = useState(null);
  if (!sources || sources.length === 0) return null;
  const active = sources.find((s) => s.index === open);
  return (
    <div className="mt-3 border-t border-slate-100 pt-3">
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Sources</p>
      <div className="flex flex-wrap gap-2">
        {sources.map((s) => (
          <button
            key={s.index}
            onClick={() => setOpen(open === s.index ? null : s.index)}
            className={cn(
              "rounded-lg px-2.5 py-1 text-xs font-medium transition-colors",
              open === s.index
                ? "bg-indigo-600 text-white"
                : "bg-indigo-50 text-indigo-700 hover:bg-indigo-100"
            )}
          >
            [{s.index}] {s.document_name} · {s.label}
          </button>
        ))}
      </div>
      {active && (
        <div className="mt-2 rounded-xl bg-slate-50 p-3 text-xs leading-relaxed text-slate-600">
          {active.section && <span className="font-semibold text-slate-700">{active.section} — </span>}
          {active.snippet}
        </div>
      )}
    </div>
  );
}

function Message({ m }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(m.content);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* ignore */
    }
  };

  if (m.role === "user") {
    return (
      <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="flex justify-end">
        <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-gradient-to-r from-indigo-600 to-violet-600 px-4 py-2.5 text-sm text-white">
          {m.content}
        </div>
      </motion.div>
    );
  }
  return (
    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="flex gap-3">
      <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
        <Brain className="h-4 w-4" />
      </div>
      <div className="max-w-[88%] rounded-2xl rounded-tl-md border border-slate-200 bg-white px-4 py-3 shadow-sm">
        <FormattedText text={m.content} className="text-slate-800" />
        <Sources sources={m.sources} />
        <div className="mt-2 flex justify-end">
          <button onClick={copy} className="btn-ghost btn-sm">
            {copied ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
            {copied ? "Copied" : "Copy answer"}
          </button>
        </div>
      </div>
    </motion.div>
  );
}

export default function Assistant() {
  const toast = useToast();
  const { docs, loading, reload } = useDocuments();
  const [params, setParams] = useSearchParams();
  const paramId = params.get("c");

  const [selected, setSelected] = useState([]);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [suggestions, setSuggestions] = useState([]);
  const convoRef = useRef(null);
  const firstLoad = useRef(true);
  const bottomRef = useRef(null);

  const ready = docs.filter((d) => d.status === "ready");
  const activeSelection = selected.filter((id) => ready.some((d) => d.id === id));

  const openConversation = async (id) => {
    try {
      const convo = await api.get(`/conversations/${id}`);
      convoRef.current = convo.id;
      localStorage.setItem(KEY, String(convo.id));
      setMessages(convo.messages);
      setSelected(convo.document_ids || []);
    } catch (e) {
      if (e.status === 404) localStorage.removeItem(KEY);
      else toast.error(e.message);
    }
  };

  useEffect(() => {
    const id = paramId || (firstLoad.current ? localStorage.getItem(KEY) : null);
    firstLoad.current = false;
    if (!id || String(id) === String(convoRef.current)) return;
    openConversation(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [paramId]);

  useEffect(() => {
    if (!ready.length) {
      setSuggestions([]);
      return;
    }
    api
      .get(`/chat/suggestions?document_ids=${activeSelection.join(",")}`)
      .then((d) => setSuggestions(d.suggestions))
      .catch(() => setSuggestions([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready.map((d) => d.id).join(","), activeSelection.join(",")]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const toggleDoc = (id) =>
    setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  const send = async (text) => {
    const question = (text ?? input).trim();
    if (!question || sending) return;
    if (!ready.length) {
      toast.error("Upload a document and wait for it to finish processing first.");
      return;
    }
    setMessages((m) => [...m, { id: `tmp-${Date.now()}`, role: "user", content: question, sources: [] }]);
    setInput("");
    setSending(true);
    try {
      const res = await api.post("/chat", {
        question,
        conversation_id: convoRef.current,
        document_ids: activeSelection,
      });
      setMessages((m) => [...m.slice(0, -1), res.user_message, res.assistant_message]);
      if (convoRef.current !== res.conversation_id) {
        convoRef.current = res.conversation_id;
        localStorage.setItem(KEY, String(res.conversation_id));
        setParams({ c: res.conversation_id }, { replace: true });
      }
    } catch (e) {
      toast.error(e.message);
      setMessages((m) => m.slice(0, -1));
      setInput(question);
    } finally {
      setSending(false);
    }
  };

  const newChat = () => {
    convoRef.current = null;
    localStorage.removeItem(KEY);
    setMessages([]);
    setParams({});
  };

  const clearChat = async () => {
    if (!convoRef.current) return setMessages([]);
    if (!window.confirm("Clear all messages in this conversation?")) return;
    try {
      await api.del(`/conversations/${convoRef.current}/messages`);
      setMessages([]);
      toast.success("Conversation cleared.");
    } catch (e) {
      toast.error(e.message);
    }
  };

  const onKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  };

  return (
    <div>
      <PageHeader
        title="AI Document Assistant"
        subtitle="Ask questions about your documents. Answers come only from your material, with citations."
        actions={
          <>
            <button className="btn-secondary" onClick={newChat}>
              <Plus className="h-4 w-4" /> New chat
            </button>
            <button className="btn-secondary" onClick={clearChat} disabled={!messages.length}>
              <Eraser className="h-4 w-4" /> Clear
            </button>
          </>
        }
      />

      <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
        <div className="space-y-4">
          <UploadZone compact onUploaded={reload} />
          <div className="card p-4">
            <p className="label">Search scope</p>
            <p className="mb-3 text-xs text-slate-400">
              {activeSelection.length === 0
                ? "Searching all ready documents. Tick documents to narrow it down."
                : `Searching ${activeSelection.length} selected document${activeSelection.length > 1 ? "s" : ""}.`}
            </p>
            {loading && <Skeleton className="h-16" />}
            {!loading && docs.length === 0 && <p className="text-sm text-slate-500">No documents uploaded yet.</p>}
            <ul className="space-y-2">
              {docs.map((d) => (
                <li key={d.id} className="rounded-xl border border-slate-200 p-2.5">
                  <label className={cn("flex items-center gap-2.5", d.status === "ready" ? "cursor-pointer" : "opacity-70")}>
                    <input
                      type="checkbox"
                      className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-300"
                      disabled={d.status !== "ready"}
                      checked={selected.includes(d.id)}
                      onChange={() => toggleDoc(d.id)}
                    />
                    <FileText className="h-4 w-4 shrink-0 text-slate-400" />
                    <span className="min-w-0 flex-1 truncate text-sm text-slate-700">{d.original_name}</span>
                    {d.status !== "ready" && <StatusBadge status={d.status} />}
                  </label>
                  {d.status === "processing" && (
                    <div className="mt-2">
                      <ProgressBar value={d.progress ? d.progress.percent : 2} />
                      <p className="mt-1 text-[11px] text-slate-400">{d.progress ? d.progress.stage : "Starting…"}</p>
                    </div>
                  )}
                  {d.status === "failed" && <p className="mt-1 text-[11px] text-rose-600">{d.error_message}</p>}
                </li>
              ))}
            </ul>
          </div>
        </div>

        <div className="card flex h-[calc(100vh-11rem)] min-h-[520px] flex-col overflow-hidden">
          <div className="flex-1 space-y-5 overflow-y-auto p-5">
            {messages.length === 0 && !sending && (
              <div className="flex h-full flex-col items-center justify-center text-center">
                {ready.length === 0 ? (
                  <EmptyState
                    icon={MessageSquareText}
                    title="Upload a document to start"
                    text="Once a document is processed you can ask it anything."
                    action={
                      <Link to="/documents" className="btn-primary">
                        Go to My Documents
                      </Link>
                    }
                  />
                ) : (
                  <>
                    <div className="mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-600 to-violet-600 text-white">
                      <Brain className="h-7 w-7" />
                    </div>
                    <h3 className="text-lg font-semibold text-slate-900">Ask about your documents</h3>
                    <p className="mt-1 max-w-md text-sm text-slate-500">
                      Try one of these, or type your own question below.
                    </p>
                    <div className="mt-4 flex max-w-xl flex-wrap justify-center gap-2">
                      {suggestions.map((s) => (
                        <button
                          key={s}
                          onClick={() => send(s)}
                          className="rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-sm text-slate-700 transition-colors hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
                        >
                          {s}
                        </button>
                      ))}
                    </div>
                  </>
                )}
              </div>
            )}

            {messages.map((m) => (
              <Message key={m.id} m={m} />
            ))}

            {sending && (
              <div className="flex gap-3">
                <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                  <Brain className="h-4 w-4" />
                </div>
                <div className="rounded-2xl rounded-tl-md border border-slate-200 bg-white px-4 py-3 text-sm text-slate-500 shadow-sm">
                  <span className="flex items-center gap-2">
                    <Spinner className="text-indigo-600" /> Searching your documents and thinking…
                  </span>
                  <span className="mt-1 block text-xs text-slate-400">Local models can take up to a minute.</span>
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          <div className="border-t border-slate-200 bg-slate-50/60 p-3">
            <div className="flex items-end gap-2">
              <textarea
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={onKeyDown}
                maxLength={2000}
                disabled={sending}
                placeholder={ready.length ? "Ask a question… (Enter to send, Shift+Enter for new line)" : "Upload a document first…"}
                className="input max-h-32 min-h-[42px] resize-none"
              />
              <button className="btn-primary h-[42px]" onClick={() => send()} disabled={sending || !input.trim()}>
                <Send className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}