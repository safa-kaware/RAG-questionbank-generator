import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { Check, ChevronLeft, ChevronRight, Layers, RotateCcw, Shuffle, Sparkles, Undo2 } from "lucide-react";
import { api, qs } from "../lib/api";
import { useDocuments } from "../lib/hooks";
import { DIFFICULTIES, cn } from "../lib/utils";
import { useToast } from "../components/Toast";
import { EmptyState, ErrorBanner, PageHeader, ProgressBar, Skeleton, Spinner } from "../components/ui";

const STATUS_FILTERS = [
  { id: "", label: "All" },
  { id: "new", label: "New" },
  { id: "revision", label: "Needs revision" },
  { id: "understood", label: "Understood" },
];

const STATUS_BADGE = {
  new: "bg-slate-100 text-slate-600",
  understood: "bg-emerald-50 text-emerald-700",
  revision: "bg-amber-50 text-amber-700",
};

const COUNTS = [5, 10, 15, 20];

export default function Flashcards() {
  const toast = useToast();
  const { docs } = useDocuments();
  const ready = docs.filter((d) => d.status === "ready");

  const [docId, setDocId] = useState("");
  const defaultApplied = useRef(false);

  const [cards, setCards] = useState([]);
  const [stats, setStats] = useState({ total: 0, new: 0, understood: 0, revision: 0 });
  const [status, setStatus] = useState("");
  const [idx, setIdx] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [count, setCount] = useState(10);
  const [difficulty, setDifficulty] = useState("medium");
  const [generating, setGenerating] = useState(false);

  // Open on the first ready document (once), instead of "All documents".
  useEffect(() => {
    if (!defaultApplied.current && ready.length) {
      defaultApplied.current = true;
      setDocId(String(ready[0].id));
    }
  }, [ready]);

  const loadStats = useCallback(async () => {
    try {
      const data = await api.get("/flashcards" + qs({ document_id: docId }));
      setStats(data.stats);
    } catch {
      /* ignore */
    }
  }, [docId]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.get("/flashcards" + qs({ status, document_id: docId }));
      setCards(data.flashcards);
      setStats(data.stats);
      setIdx(0);
      setFlipped(false);
      setError("");
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [status, docId]);

  useEffect(() => {
    load();
  }, [load]);

  const go = useCallback(
    (delta) => {
      if (!cards.length) return;
      setFlipped(false);
      setIdx((i) => (i + delta + cards.length) % cards.length);
    },
    [cards.length]
  );

  useEffect(() => {
    const onKey = (e) => {
      if (["INPUT", "SELECT", "TEXTAREA"].includes(e.target.tagName)) return;
      if (e.key === "ArrowRight") go(1);
      else if (e.key === "ArrowLeft") go(-1);
      else if (e.key === " ") {
        e.preventDefault();
        setFlipped((f) => !f);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go]);

  const selectedDoc = ready.find((d) => String(d.id) === docId);

  const generate = async () => {
    if (!selectedDoc) {
      toast.error("Choose a specific document to generate flashcards from.");
      return;
    }
    setGenerating(true);
    try {
      const res = await api.post("/questions/generate", {
        document_id: selectedDoc.id,
        question_type: "flashcard",
        count: Number(count),
        difficulty,
      });
      if (res.generated < res.requested) toast.info(res.message);
      else toast.success(`Created ${res.generated} flashcards from ${selectedDoc.original_name}.`);
      setStatus("");
      await load();
    } catch (e) {
      toast.error(e.message);
    } finally {
      setGenerating(false);
    }
  };

  const mark = async (newStatus) => {
    const card = cards[idx];
    if (!card) return;
    try {
      await api.put(`/flashcards/${card.id}/status`, { status: newStatus });
      setCards((l) => l.map((c) => (c.id === card.id ? { ...c, status: newStatus } : c)));
      loadStats();
      if (cards.length > 1) go(1);
      else setFlipped(false);
    } catch (e) {
      toast.error(e.message);
    }
  };

  const shuffle = () => {
    setCards((l) => [...l].sort(() => Math.random() - 0.5));
    setIdx(0);
    setFlipped(false);
  };

  const resetProgress = async () => {
    const scope = selectedDoc ? `for "${selectedDoc.original_name}"` : "for all documents";
    if (!window.confirm(`Reset flashcard progress ${scope}?`)) return;
    try {
      await api.post("/flashcards/reset" + qs({ document_id: docId }));
      toast.success("Progress reset.");
      load();
    } catch (e) {
      toast.error(e.message);
    }
  };

  const card = cards[idx];
  const pct = stats.total ? (stats.understood / stats.total) * 100 : 0;

  return (
    <div>
      <PageHeader
        title="Flashcards"
        subtitle="Pick a document, generate flashcards from it, then flip and track what you've understood. Use ← → keys and Space."
        actions={
          <>
            <button className="btn-secondary" onClick={shuffle} disabled={cards.length < 2}>
              <Shuffle className="h-4 w-4" /> Shuffle
            </button>
            <button className="btn-secondary" onClick={resetProgress} disabled={!stats.total}>
              <RotateCcw className="h-4 w-4" /> Reset progress
            </button>
          </>
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} />}

      <div className="card mb-5 p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-[220px] flex-1">
            <label className="label">Document</label>
            <select className="input" value={docId} onChange={(e) => setDocId(e.target.value)}>
              <option value="">All documents</option>
              {ready.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.original_name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="label">Cards to generate</label>
            <select className="input w-auto" value={count} onChange={(e) => setCount(e.target.value)} disabled={generating}>
              {COUNTS.map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="label">Difficulty</label>
            <select className="input w-auto" value={difficulty} onChange={(e) => setDifficulty(e.target.value)} disabled={generating}>
              {DIFFICULTIES.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.label}
                </option>
              ))}
            </select>
          </div>
          <button
            className="btn-primary"
            onClick={generate}
            disabled={generating || !selectedDoc}
            title={selectedDoc ? "" : "Choose a specific document first"}
          >
            {generating ? <Spinner /> : <Sparkles className="h-4 w-4" />}
            {generating ? "Generating…" : "Generate flashcards"}
          </button>
        </div>
        {generating && (
          <p className="mt-3 flex items-center gap-2 text-sm text-slate-500">
            <Spinner className="text-indigo-600" /> Writing flashcards with your local model. This can take 30–90 seconds…
          </p>
        )}
        {!selectedDoc && !generating && ready.length > 0 && (
          <p className="mt-3 text-xs text-slate-400">Select a document above to generate new flashcards from it.</p>
        )}
      </div>

      {stats.total > 0 && (
        <div className="card mb-5 p-4">
          <div className="mb-2 flex flex-wrap gap-2 text-xs">
            <span className="badge bg-slate-100 text-slate-600">{stats.new} new</span>
            <span className="badge bg-amber-50 text-amber-700">{stats.revision} need revision</span>
            <span className="badge bg-emerald-50 text-emerald-700">{stats.understood} understood</span>
            <span className="ml-auto text-slate-400">{Math.round(pct)}% mastered</span>
          </div>
          <ProgressBar value={pct} />
        </div>
      )}

      <div className="mb-5 inline-flex rounded-xl bg-slate-100 p-1">
        {STATUS_FILTERS.map((f) => (
          <button
            key={f.id}
            onClick={() => setStatus(f.id)}
            className={cn(
              "rounded-lg px-3 py-1.5 text-xs font-medium transition-all",
              status === f.id ? "bg-white text-indigo-700 shadow-sm" : "text-slate-600 hover:text-slate-900"
            )}
          >
            {f.label}
          </button>
        ))}
      </div>

      {(loading || generating) && <Skeleton className="mx-auto h-80 max-w-2xl" />}

      {!loading && !generating && !error && cards.length === 0 && (
        <>
          {ready.length === 0 ? (
            <EmptyState
              icon={Layers}
              title="No documents ready"
              text="Upload and process a document first, then generate flashcards from it here."
              action={
                <Link to="/documents" className="btn-primary">
                  Go to My Documents
                </Link>
              }
            />
          ) : (
            <EmptyState
              icon={Layers}
              title={stats.total ? "No cards match this filter" : "No flashcards for this selection yet"}
              text={
                stats.total
                  ? "Try a different status filter."
                  : selectedDoc
                  ? `Click "Generate flashcards" to create cards from ${selectedDoc.original_name}.`
                  : "Select a document above and click Generate flashcards."
              }
            />
          )}
        </>
      )}

      {!loading && !generating && card && (
        <div className="mx-auto max-w-2xl">
          <div className="mb-3 flex items-center justify-between text-sm text-slate-500">
            <span>
              Card {idx + 1} of {cards.length}
            </span>
            <span className={cn("badge capitalize", STATUS_BADGE[card.status])}>{card.status}</span>
          </div>

          <div style={{ perspective: 1200 }} onClick={() => setFlipped((f) => !f)} className="cursor-pointer">
            <motion.div
              animate={{ rotateY: flipped ? 180 : 0 }}
              transition={{ duration: 0.45 }}
              style={{ transformStyle: "preserve-3d" }}
              className="relative h-80"
            >
              <div
                style={{ backfaceVisibility: "hidden", WebkitBackfaceVisibility: "hidden" }}
                className="card absolute inset-0 flex flex-col items-center justify-center p-8 text-center"
              >
                <span className="mb-3 text-xs font-semibold uppercase tracking-wide text-indigo-500">Question</span>
                <p className="text-xl font-semibold leading-relaxed text-slate-900">{card.front}</p>
                <span className="mt-6 text-xs text-slate-400">Click to reveal the answer</span>
              </div>
              <div
                style={{
                  backfaceVisibility: "hidden",
                  WebkitBackfaceVisibility: "hidden",
                  transform: "rotateY(180deg)",
                }}
                className="absolute inset-0 flex flex-col items-center justify-center overflow-y-auto rounded-2xl bg-gradient-to-br from-indigo-600 to-violet-600 p-8 text-center text-white shadow-lg"
              >
                <span className="mb-3 text-xs font-semibold uppercase tracking-wide text-indigo-200">Answer</span>
                <p className="whitespace-pre-wrap text-lg leading-relaxed">{card.back}</p>
              </div>
            </motion.div>
          </div>

          {card.source_ref && <p className="mt-3 text-center text-xs text-slate-400">Source: {card.source_ref}</p>}

          <div className="mt-5 grid grid-cols-2 gap-3">
            <button className="btn-secondary border-amber-200 text-amber-700 hover:bg-amber-50" onClick={() => mark("revision")}>
              <Undo2 className="h-4 w-4" /> Needs revision
            </button>
            <button className="btn-secondary border-emerald-200 text-emerald-700 hover:bg-emerald-50" onClick={() => mark("understood")}>
              <Check className="h-4 w-4" /> Understood
            </button>
          </div>
          <div className="mt-3 flex justify-between">
            <button className="btn-ghost" onClick={() => go(-1)} disabled={cards.length < 2}>
              <ChevronLeft className="h-4 w-4" /> Previous
            </button>
            <button className="btn-ghost" onClick={() => go(1)} disabled={cards.length < 2}>
              Next <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}