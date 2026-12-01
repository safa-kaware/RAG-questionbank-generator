import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ClipboardCheck, Play, Trash2, Zap } from "lucide-react";
import { api } from "../lib/api";
import { formatDate, timeAgo } from "../lib/utils";
import { useToast } from "../components/Toast";
import { EmptyState, ErrorBanner, PageHeader, Skeleton, Spinner } from "../components/ui";

export default function Quizzes() {
  const toast = useToast();
  const navigate = useNavigate();
  const [quizzes, setQuizzes] = useState([]);
  const [attempts, setAttempts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [quickBusy, setQuickBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [q, a] = await Promise.all([api.get("/quizzes"), api.get("/attempts")]);
      setQuizzes(q.quizzes);
      setAttempts(a.attempts);
      setError("");
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const remove = async (quiz) => {
    if (!window.confirm(`Delete "${quiz.title}" and its attempt history?`)) return;
    try {
      await api.del(`/quizzes/${quiz.id}`);
      toast.success("Quiz deleted.");
      load();
    } catch (e) {
      toast.error(e.message);
    }
  };

  const quick = async () => {
    setQuickBusy(true);
    try {
      const quiz = await api.post("/quizzes", { title: "Quick quiz", limit: 10 });
      navigate(`/quizzes/${quiz.id}`);
    } catch (e) {
      toast.error(e.message);
    } finally {
      setQuickBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="My Quizzes"
        subtitle="Practice with MCQ and True/False questions from your question bank."
        actions={
          <button className="btn-primary" onClick={quick} disabled={quickBusy}>
            {quickBusy ? <Spinner /> : <Zap className="h-4 w-4" />} Quick quiz (10 random)
          </button>
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} />}
      {loading && (
        <div className="grid gap-4 md:grid-cols-2">
          {[0, 1].map((i) => (
            <Skeleton key={i} className="h-36" />
          ))}
        </div>
      )}

      {!loading && !error && quizzes.length === 0 && (
        <EmptyState
          icon={ClipboardCheck}
          title="No quizzes yet"
          text="Generate MCQs or True/False questions in the Question Bank, then create a quiz from them."
          action={
            <Link to="/question-bank" className="btn-primary">
              Go to Question Bank
            </Link>
          }
        />
      )}

      <div className="grid gap-4 md:grid-cols-2">
        {quizzes.map((q) => (
          <div key={q.id} className="card p-5 transition-shadow hover:shadow-md">
            <h3 className="font-semibold text-slate-900">{q.title}</h3>
            <p className="mt-1 text-xs text-slate-400">Created {formatDate(q.created_at)}</p>
            <div className="mt-3 flex flex-wrap gap-2 text-xs">
              <span className="badge bg-indigo-50 text-indigo-700">{q.question_count} questions</span>
              <span className="badge bg-slate-100 text-slate-600">{q.attempt_count} attempts</span>
              {q.best_percentage !== null && (
                <span className="badge bg-emerald-50 text-emerald-700">Best {Math.round(q.best_percentage)}%</span>
              )}
            </div>
            <div className="mt-4 flex gap-2">
              <Link to={`/quizzes/${q.id}`} className="btn-primary btn-sm">
                <Play className="h-3.5 w-3.5" /> {q.attempt_count ? "Retake" : "Start"}
              </Link>
              <button className="btn-danger btn-sm" onClick={() => remove(q)}>
                <Trash2 className="h-3.5 w-3.5" /> Delete
              </button>
            </div>
          </div>
        ))}
      </div>

      {attempts.length > 0 && (
        <div className="mt-8">
          <h2 className="mb-3 text-lg font-semibold text-slate-900">Recent attempts</h2>
          <div className="card divide-y divide-slate-100">
            {attempts.slice(0, 10).map((a) => (
              <Link key={a.id} to={`/attempts/${a.id}`} className="flex items-center gap-4 px-4 py-3 transition-colors hover:bg-slate-50">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-800">{a.quiz_title}</p>
                  <p className="text-xs text-slate-400">{timeAgo(a.completed_at)}</p>
                </div>
                <span className="text-sm text-slate-500">
                  {a.score}/{a.total}
                </span>
                <span className="badge bg-indigo-50 text-indigo-700">{Math.round(a.percentage)}%</span>
              </Link>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}