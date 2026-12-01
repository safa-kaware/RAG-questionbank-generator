import { useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, Flag, RotateCcw, XCircle } from "lucide-react";
import { cn } from "../lib/utils";

const FILTERS = [
  { id: "all", label: "All" },
  { id: "wrong", label: "Incorrect" },
  { id: "marked", label: "Marked for review" },
];

export default function QuizResult({ result, onRetake }) {
  const [filter, setFilter] = useState("all");
  const pct = Math.round(result.percentage);
  const radius = 54;
  const circumference = 2 * Math.PI * radius;
  const color = pct >= 80 ? "#10b981" : pct >= 50 ? "#f59e0b" : "#f43f5e";
  const message =
    pct >= 80
      ? "Excellent work!"
      : pct >= 50
      ? "Good effort. Review the explanations below."
      : "Keep practising. Read the explanations and try again.";

  const items = result.items.filter((i) =>
    filter === "all" ? true : filter === "wrong" ? !i.is_correct : i.marked_for_review
  );

  return (
    <div className="space-y-6">
      <div className="card flex flex-col items-center gap-6 p-8 text-center sm:flex-row sm:text-left">
        <div className="relative h-36 w-36 shrink-0">
          <svg viewBox="0 0 120 120" className="h-full w-full -rotate-90">
            <circle cx="60" cy="60" r={radius} fill="none" stroke="#e2e8f0" strokeWidth="10" />
            <circle
              cx="60"
              cy="60"
              r={radius}
              fill="none"
              stroke={color}
              strokeWidth="10"
              strokeLinecap="round"
              strokeDasharray={`${(circumference * pct) / 100} ${circumference}`}
              style={{ transition: "stroke-dasharray 0.8s ease" }}
            />
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center">
            <span className="text-3xl font-bold text-slate-900">{pct}%</span>
            <span className="text-xs text-slate-500">
              {result.score}/{result.total}
            </span>
          </div>
        </div>
        <div className="flex-1">
          <h2 className="text-2xl font-bold text-slate-900">{message}</h2>
          <p className="mt-1 text-sm text-slate-500">
            {result.quiz_title}: you answered {result.score} of {result.total} correctly.
          </p>
          <div className="mt-4 flex flex-wrap justify-center gap-2 sm:justify-start">
            {onRetake && (
              <button className="btn-primary" onClick={onRetake}>
                <RotateCcw className="h-4 w-4" /> Retake quiz
              </button>
            )}
            <Link to="/quizzes" className="btn-secondary">
              Back to quizzes
            </Link>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <h3 className="mr-2 text-lg font-semibold text-slate-900">Answer review</h3>
        {FILTERS.map((f) => (
          <button
            key={f.id}
            onClick={() => setFilter(f.id)}
            className={cn(
              "rounded-full px-3 py-1 text-xs font-medium transition-colors",
              filter === f.id ? "bg-indigo-600 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50"
            )}
          >
            {f.label}
          </button>
        ))}
      </div>

      {items.length === 0 && (
        <p className="rounded-2xl border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500">
          Nothing to show for this filter.
        </p>
      )}

      <div className="space-y-4">
        {items.map((item, i) => (
          <div key={item.question_id} className="card p-5">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <span
                className={cn(
                  "badge",
                  item.is_correct ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"
                )}
              >
                {item.is_correct ? "Correct" : item.selected_label ? "Incorrect" : "Not answered"}
              </span>
              {item.marked_for_review && (
                <span className="badge bg-amber-50 text-amber-700">
                  <Flag className="h-3 w-3" /> Marked
                </span>
              )}
              <span className="text-xs text-slate-400">Question {i + 1}</span>
            </div>
            <p className="font-medium text-slate-900">{item.question_text}</p>
            <div className="mt-3 space-y-2">
              {item.options.map((o) => {
                const picked = item.selected_label === o.label;
                return (
                  <div
                    key={o.label}
                    className={cn(
                      "flex items-start gap-3 rounded-xl border px-3 py-2 text-sm",
                      o.is_correct
                        ? "border-emerald-300 bg-emerald-50 text-emerald-900"
                        : picked
                        ? "border-rose-300 bg-rose-50 text-rose-900"
                        : "border-slate-200 text-slate-700"
                    )}
                  >
                    <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-white/70 text-xs font-semibold ring-1 ring-slate-200">
                      {o.label}
                    </span>
                    <span className="flex-1">
                      {o.text}
                      {picked && <span className="ml-2 text-xs font-medium opacity-70">(your answer)</span>}
                    </span>
                    {o.is_correct && <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />}
                    {picked && !o.is_correct && <XCircle className="h-4 w-4 shrink-0 text-rose-600" />}
                  </div>
                );
              })}
            </div>
            {item.explanation && (
              <p className="mt-3 rounded-xl bg-slate-50 p-3 text-sm text-slate-600">
                <span className="font-semibold text-slate-700">Explanation: </span>
                {item.explanation}
              </p>
            )}
            {item.source_ref && <p className="mt-2 text-xs text-slate-400">Source: {item.source_ref}</p>}
          </div>
        ))}
      </div>
    </div>
  );
}