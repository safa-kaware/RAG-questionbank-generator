import { useEffect, useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { ClipboardCheck, FolderOpen, ListChecks, Save, Search, Sparkles } from "lucide-react";
import { api, qs } from "../lib/api";
import { useDocuments } from "../lib/hooks";
import { DIFFICULTIES, QUESTION_TYPES, cn, isGradable } from "../lib/utils";
import { useToast } from "../components/Toast";
import QuestionCard from "../components/QuestionCard";
import { EmptyState, PageHeader, Skeleton, Spinner } from "../components/ui";

export default function QuestionBank() {
  const toast = useToast();
  const navigate = useNavigate();
  const { docs } = useDocuments();
  const ready = docs.filter((d) => d.status === "ready");

  const [tab, setTab] = useState("generate");
  const [form, setForm] = useState({ documentId: "", topic: "", type: "mcq", count: 5, difficulty: "medium" });
  const [topics, setTopics] = useState([]);
  const [generating, setGenerating] = useState(false);
  const [batch, setBatch] = useState([]);
  const [busyId, setBusyId] = useState(null);

  const [bank, setBank] = useState([]);
  const [bankLoading, setBankLoading] = useState(false);
  const [bankTopics, setBankTopics] = useState([]);
  const [filters, setFilters] = useState({ type: "", difficulty: "", topic: "" });
  const [search, setSearch] = useState("");
  const [debounced, setDebounced] = useState("");

  const set = (patch) => setForm((f) => ({ ...f, ...patch }));

  useEffect(() => {
    if (!form.documentId && ready.length) set({ documentId: String(ready[0].id) });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready.length]);

  useEffect(() => {
    if (!form.documentId) return;
    set({ topic: "" });
    api
      .get(`/documents/${form.documentId}/topics`)
      .then((d) => setTopics(d.topics))
      .catch(() => setTopics([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [form.documentId]);

  useEffect(() => {
    const t = setTimeout(() => setDebounced(search), 300);
    return () => clearTimeout(t);
  }, [search]);

  const loadBank = async () => {
    setBankLoading(true);
    try {
      const data = await api.get(
        "/questions" +
          qs({
            scope: "saved",
            type: filters.type,
            difficulty: filters.difficulty,
            topic: filters.topic,
            search: debounced,
          })
      );
      setBank(data.questions);
      const t = await api.get("/questions/topics?scope=saved");
      setBankTopics(t.topics);
    } catch (e) {
      toast.error(e.message);
    } finally {
      setBankLoading(false);
    }
  };

  useEffect(() => {
    if (tab === "bank") loadBank();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, filters.type, filters.difficulty, filters.topic, debounced]);

  const generate = async () => {
    if (!form.documentId) return toast.error("Choose a document first.");
    setGenerating(true);
    setBatch([]);
    try {
      const res = await api.post("/questions/generate", {
        document_id: Number(form.documentId),
        topic: form.topic || null,
        question_type: form.type,
        count: Number(form.count),
        difficulty: form.difficulty,
      });
      setBatch(res.questions);
      if (res.generated < res.requested) toast.info(res.message);
      else toast.success(res.message);
    } catch (e) {
      toast.error(e.message);
    } finally {
      setGenerating(false);
    }
  };

  // Handlers shared by the generated list and the saved bank.
  const makeActions = (setList, removeOnUnsave) => ({
    onToggleSave: async (q) => {
      setBusyId(q.id);
      try {
        const updated = await api.put(`/questions/${q.id}/saved`, { saved: !q.is_saved });
        setList((l) =>
          removeOnUnsave && !updated.is_saved
            ? l.filter((x) => x.id !== q.id)
            : l.map((x) => (x.id === q.id ? updated : x))
        );
        toast.success(updated.is_saved ? "Saved to your question bank." : "Removed from your bank.");
      } catch (e) {
        toast.error(e.message);
      } finally {
        setBusyId(null);
      }
    },
    onRegenerate: async (q) => {
      setBusyId(q.id);
      try {
        const updated = await api.post(`/questions/${q.id}/regenerate`);
        setList((l) => l.map((x) => (x.id === q.id ? updated : x)));
        toast.success("Question regenerated.");
      } catch (e) {
        toast.error(e.message);
      } finally {
        setBusyId(null);
      }
    },
    onDelete: async (q) => {
      if (!window.confirm("Delete this question permanently?")) return;
      setBusyId(q.id);
      try {
        await api.del(`/questions/${q.id}`);
        setList((l) => l.filter((x) => x.id !== q.id));
        toast.success("Question deleted.");
      } catch (e) {
        toast.error(e.message);
      } finally {
        setBusyId(null);
      }
    },
  });

  const batchActions = makeActions(setBatch, false);
  const bankActions = makeActions(setBank, true);

  const saveAll = async () => {
    const ids = batch.filter((q) => !q.is_saved && q.question_type !== "flashcard").map((q) => q.id);
    if (!ids.length) return toast.info("Everything is already saved.");
    try {
      await api.post("/questions/save-batch", { question_ids: ids });
      setBatch((l) => l.map((q) => (ids.includes(q.id) ? { ...q, is_saved: true } : q)));
      toast.success(`Saved ${ids.length} questions.`);
    } catch (e) {
      toast.error(e.message);
    }
  };

  const createQuiz = async (list, title) => {
    const ids = list.filter(isGradable).map((q) => q.id).slice(0, 50);
    if (!ids.length) return toast.error("Quizzes need MCQ or True/False questions.");
    try {
      await api.post("/questions/save-batch", { question_ids: ids });
      const quiz = await api.post("/quizzes", { title, question_ids: ids });
      toast.success(`Quiz created with ${quiz.question_count} questions.`);
      navigate(`/quizzes/${quiz.id}`);
    } catch (e) {
      toast.error(e.message);
    }
  };

  const gradableInBatch = batch.filter(isGradable).length;
  const gradableInBank = bank.filter(isGradable).length;

  return (
    <div>
      <PageHeader
        title="Intelligent Question Bank"
        subtitle="Generate exam questions from your own material, save them, and turn them into quizzes."
      />

      <div className="mb-5 inline-flex rounded-xl bg-slate-100 p-1">
        {[
          { id: "generate", label: "Generate", icon: Sparkles },
          { id: "bank", label: "Saved questions", icon: ListChecks },
        ].map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            onClick={() => setTab(id)}
            className={cn(
              "flex items-center gap-2 rounded-lg px-4 py-1.5 text-sm font-medium transition-all",
              tab === id ? "bg-white text-indigo-700 shadow-sm" : "text-slate-600 hover:text-slate-900"
            )}
          >
            <Icon className="h-4 w-4" /> {label}
          </button>
        ))}
      </div>

      {tab === "generate" && (
        <div className="grid gap-6 lg:grid-cols-[340px_1fr]">
          <div className="card h-fit space-y-5 p-5">
            {ready.length === 0 ? (
              <EmptyState
                icon={FolderOpen}
                title="No ready documents"
                text="Upload and process a document first."
                action={<Link to="/documents" className="btn-primary">Upload a document</Link>}
              />
            ) : (
              <>
                <div>
                  <label className="label">Document</label>
                  <select className="input" value={form.documentId} onChange={(e) => set({ documentId: e.target.value })}>
                    {ready.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.original_name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="label">Chapter / topic</label>
                  <select className="input" value={form.topic} onChange={(e) => set({ topic: e.target.value })}>
                    <option value="">All topics</option>
                    {topics.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="label">Question type</label>
                  <div className="grid grid-cols-2 gap-2">
                    {QUESTION_TYPES.map((t) => (
                      <button
                        key={t.id}
                        onClick={() => set({ type: t.id })}
                        className={cn(
                          "rounded-xl border px-3 py-2 text-left text-sm font-medium transition-all",
                          form.type === t.id
                            ? "border-indigo-500 bg-indigo-50 text-indigo-700"
                            : "border-slate-200 text-slate-600 hover:border-slate-300 hover:bg-slate-50"
                        )}
                      >
                        {t.label}
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <label className="label">Difficulty</label>
                  <div className="grid grid-cols-3 gap-2">
                    {DIFFICULTIES.map((d) => (
                      <button
                        key={d.id}
                        onClick={() => set({ difficulty: d.id })}
                        className={cn(
                          "rounded-xl border px-3 py-2 text-sm font-medium transition-all",
                          form.difficulty === d.id
                            ? "border-indigo-500 bg-indigo-50 text-indigo-700"
                            : "border-slate-200 text-slate-600 hover:bg-slate-50"
                        )}
                      >
                        {d.label}
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <label className="label">Number of questions: {form.count}</label>
                  <input
                    type="range"
                    min="1"
                    max="20"
                    value={form.count}
                    onChange={(e) => set({ count: e.target.value })}
                    className="w-full accent-indigo-600"
                  />
                </div>
                <button className="btn-primary w-full" onClick={generate} disabled={generating}>
                  {generating ? <Spinner /> : <Sparkles className="h-4 w-4" />}
                  {generating ? "Generating…" : "Generate questions"}
                </button>
              </>
            )}
          </div>

          <div className="space-y-4">
            {generating && (
              <>
                <div className="card flex items-center gap-3 p-4 text-sm text-slate-600">
                  <Spinner className="text-indigo-600" />
                  Writing questions with your local model. This can take 30–90 seconds…
                </div>
                {[0, 1, 2].map((i) => (
                  <Skeleton key={i} className="h-44" />
                ))}
              </>
            )}

            {!generating && batch.length === 0 && (
              <EmptyState
                icon={Sparkles}
                title="Your generated questions will appear here"
                text="Choose a document, a question type and difficulty, then click Generate."
              />
            )}

            {!generating && batch.length > 0 && (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm font-medium text-slate-600">{batch.length} questions generated</p>
                  <div className="flex gap-2">
                    {batch[0].question_type !== "flashcard" && (
                      <button className="btn-secondary btn-sm" onClick={saveAll}>
                        <Save className="h-3.5 w-3.5" /> Save all
                      </button>
                    )}
                    {gradableInBatch > 0 && (
                      <button className="btn-primary btn-sm" onClick={() => createQuiz(batch, "Generated quiz")}>
                        <ClipboardCheck className="h-3.5 w-3.5" /> Create quiz
                      </button>
                    )}
                    {batch[0].question_type === "flashcard" && (
                      <Link to="/flashcards" className="btn-primary btn-sm">
                        Study flashcards
                      </Link>
                    )}
                  </div>
                </div>
                {batch.map((q, i) => (
                  <QuestionCard key={q.id} q={q} index={i} busy={busyId === q.id} {...batchActions} />
                ))}
              </>
            )}
          </div>
        </div>
      )}

      {tab === "bank" && (
        <div>
          <div className="card mb-5 flex flex-wrap items-center gap-3 p-4">
            <div className="relative min-w-[200px] flex-1">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                className="input pl-9"
                placeholder="Search questions…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <select className="input w-auto" value={filters.type} onChange={(e) => setFilters((f) => ({ ...f, type: e.target.value }))}>
              <option value="">All types</option>
              {QUESTION_TYPES.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.label}
                </option>
              ))}
            </select>
            <select className="input w-auto" value={filters.difficulty} onChange={(e) => setFilters((f) => ({ ...f, difficulty: e.target.value }))}>
              <option value="">All difficulties</option>
              {DIFFICULTIES.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.label}
                </option>
              ))}
            </select>
            <select className="input w-auto max-w-[200px]" value={filters.topic} onChange={(e) => setFilters((f) => ({ ...f, topic: e.target.value }))}>
              <option value="">All topics</option>
              {bankTopics.map((t) => (
                <option key={t.topic} value={t.topic}>
                  {t.topic} ({t.count})
                </option>
              ))}
            </select>
            {gradableInBank > 0 && (
              <button className="btn-primary" onClick={() => createQuiz(bank, "Question bank quiz")}>
                <ClipboardCheck className="h-4 w-4" /> Quiz from these ({Math.min(gradableInBank, 50)})
              </button>
            )}
          </div>

          <div className="space-y-4">
            {bankLoading && [0, 1].map((i) => <Skeleton key={i} className="h-40" />)}
            {!bankLoading && bank.length === 0 && (
              <EmptyState
                icon={ListChecks}
                title="No saved questions found"
                text="Generate questions and click Save to build your bank, or adjust the filters."
              />
            )}
            {!bankLoading &&
              bank.map((q) => <QuestionCard key={q.id} q={q} busy={busyId === q.id} {...bankActions} />)}
          </div>
        </div>
      )}
    </div>
  );
}