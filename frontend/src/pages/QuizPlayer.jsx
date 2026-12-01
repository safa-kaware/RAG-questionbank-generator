import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ChevronLeft, ChevronRight, Flag, Send } from "lucide-react";
import { api } from "../lib/api";
import { cn } from "../lib/utils";
import { useToast } from "../components/Toast";
import QuizResult from "../components/QuizResult";
import { DifficultyBadge, ErrorBanner, ProgressBar, Skeleton, Spinner } from "../components/ui";

export default function QuizPlayer() {
  const { id } = useParams();
  const toast = useToast();
  const navigate = useNavigate();
  const [quiz, setQuiz] = useState(null);
  const [error, setError] = useState("");
  const [idx, setIdx] = useState(0);
  const [answers, setAnswers] = useState({});
  const [marked, setMarked] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState(null);

  useEffect(() => {
    api
      .get(`/quizzes/${id}`)
      .then(setQuiz)
      .catch((e) => setError(e.message));
  }, [id]);

  if (error)
    return (
      <div className="space-y-4">
        <ErrorBanner message={error} />
        <Link to="/quizzes" className="btn-secondary">
          Back to quizzes
        </Link>
      </div>
    );
  if (!quiz) return <Skeleton className="h-96" />;

  const retake = () => {
    setResult(null);
    setAnswers({});
    setMarked([]);
    setIdx(0);
    window.scrollTo({ top: 0 });
  };

  if (result) return <QuizResult result={result} onRetake={retake} />;

  const total = quiz.questions.length;
  const q = quiz.questions[idx];
  const answeredCount = Object.keys(answers).length;
  const isMarked = marked.includes(q.id);

  const submit = async () => {
    const unanswered = total - answeredCount;
    if (unanswered > 0 && !window.confirm(`You have ${unanswered} unanswered question(s). Submit anyway?`)) return;
    setSubmitting(true);
    try {
      const res = await api.post(`/quizzes/${id}/submit`, {
        answers: quiz.questions.map((x) => ({
          question_id: x.id,
          selected_label: answers[x.id] || null,
          marked_for_review: marked.includes(x.id),
        })),
      });
      setResult(res);
      window.scrollTo({ top: 0 });
    } catch (e) {
      toast.error(e.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-slate-900">{quiz.title}</h1>
          <p className="text-sm text-slate-500">
            Question {idx + 1} of {total} · {answeredCount} answered
          </p>
        </div>
        <button className="btn-ghost btn-sm" onClick={() => navigate("/quizzes")}>
          Exit
        </button>
      </div>
      <ProgressBar value={(answeredCount / total) * 100} />

      <div className="card mt-5 p-6">
        <div className="mb-3 flex items-center gap-2">
          <DifficultyBadge difficulty={q.difficulty} />
          {q.topic && <span className="badge bg-slate-100 text-slate-600">{q.topic}</span>}
        </div>
        <p className="text-lg font-medium leading-relaxed text-slate-900">{q.question_text}</p>

        <div className="mt-5 space-y-3">
          {q.options.map((o) => {
            const picked = answers[q.id] === o.label;
            return (
              <button
                key={o.label}
                onClick={() => setAnswers((a) => ({ ...a, [q.id]: o.label }))}
                className={cn(
                  "flex w-full items-start gap-3 rounded-xl border-2 px-4 py-3 text-left text-sm transition-all",
                  picked
                    ? "border-indigo-500 bg-indigo-50 text-indigo-900"
                    : "border-slate-200 text-slate-700 hover:border-indigo-200 hover:bg-slate-50"
                )}
              >
                <span
                  className={cn(
                    "flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-xs font-semibold",
                    picked ? "bg-indigo-600 text-white" : "bg-slate-100 text-slate-600"
                  )}
                >
                  {o.label}
                </span>
                <span className="pt-0.5">{o.text}</span>
              </button>
            );
          })}
        </div>

        <div className="mt-6 flex flex-wrap items-center justify-between gap-2">
          <button
            className={cn("btn-sm", isMarked ? "btn bg-amber-100 text-amber-800" : "btn-secondary")}
            onClick={() => setMarked((m) => (m.includes(q.id) ? m.filter((x) => x !== q.id) : [...m, q.id]))}
          >
            <Flag className="h-3.5 w-3.5" /> {isMarked ? "Marked for review" : "Mark for review"}
          </button>
          <div className="flex gap-2">
            <button className="btn-secondary" disabled={idx === 0} onClick={() => setIdx((i) => i - 1)}>
              <ChevronLeft className="h-4 w-4" /> Previous
            </button>
            {idx < total - 1 ? (
              <button className="btn-primary" onClick={() => setIdx((i) => i + 1)}>
                Next <ChevronRight className="h-4 w-4" />
              </button>
            ) : (
              <button className="btn-primary" onClick={submit} disabled={submitting}>
                {submitting ? <Spinner /> : <Send className="h-4 w-4" />} Submit quiz
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="card mt-5 p-4">
        <div className="mb-2 flex items-center justify-between">
          <p className="label !mb-0">Question navigator</p>
          <button className="btn-primary btn-sm" onClick={submit} disabled={submitting}>
            {submitting ? <Spinner className="h-3.5 w-3.5" /> : <Send className="h-3.5 w-3.5" />} Submit
          </button>
        </div>
        <div className="flex flex-wrap gap-2">
          {quiz.questions.map((x, i) => (
            <button
              key={x.id}
              onClick={() => setIdx(i)}
              className={cn(
                "relative flex h-9 w-9 items-center justify-center rounded-lg text-sm font-medium transition-all",
                i === idx
                  ? "bg-indigo-600 text-white ring-2 ring-indigo-300"
                  : answers[x.id]
                  ? "bg-indigo-100 text-indigo-700"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200"
              )}
            >
              {i + 1}
              {marked.includes(x.id) && <span className="absolute -right-1 -top-1 h-3 w-3 rounded-full bg-amber-400 ring-2 ring-white" />}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}