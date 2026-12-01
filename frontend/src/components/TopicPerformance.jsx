import { Link } from "react-router-dom";
import { Target, Zap } from "lucide-react";
import { cn, timeAgo } from "../lib/utils";
import { EmptyState, Spinner } from "./ui";

const LEVELS = {
  weak: { label: "Weak", bar: "bg-rose-500", badge: "bg-rose-50 text-rose-700" },
  developing: { label: "Developing", bar: "bg-amber-500", badge: "bg-amber-50 text-amber-700" },
  strong: { label: "Strong", bar: "bg-emerald-500", badge: "bg-emerald-50 text-emerald-700" },
};

export default function TopicPerformance({ analytics, busy, onPractice }) {
  const topics = analytics.topics;
  const summary = analytics.summary;

  return (
    <div className="card p-5">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-rose-50 text-rose-600">
            <Target className="h-5 w-5" />
          </div>
          <div>
            <h3 className="font-semibold text-slate-900">Topic performance</h3>
            <p className="text-xs text-slate-500">Based on every quiz answer you've submitted.</p>
          </div>
        </div>
        {summary.needs_practice > 0 && (
          <button className="btn-primary" onClick={() => onPractice(null)} disabled={busy}>
            {busy ? <Spinner /> : <Zap className="h-4 w-4" />} Practice weak topics
          </button>
        )}
      </div>

      {topics.length === 0 ? (
        <EmptyState
          icon={Target}
          title="No quiz data yet"
          text="Take a quiz and your strengths and weak spots will appear here."
          action={
            <Link to="/quizzes" className="btn-primary">
              Go to quizzes
            </Link>
          }
        />
      ) : (
        <>
          <div className="mb-4 flex flex-wrap gap-2 text-xs">
            <span className="badge bg-indigo-50 text-indigo-700">
              Overall accuracy {summary.overall_accuracy}%
            </span>
            <span className="badge bg-slate-100 text-slate-600">{summary.answered} answers analysed</span>
            {summary.weak_count > 0 && (
              <span className="badge bg-rose-50 text-rose-700">
                {summary.weak_count} weak topic{summary.weak_count > 1 ? "s" : ""}
              </span>
            )}
          </div>

          <ul className="space-y-4">
            {topics.map((t) => {
              const level = LEVELS[t.level];
              return (
                <li key={t.topic}>
                  <div className="mb-1.5 flex flex-wrap items-center gap-2">
                    <span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-800">{t.topic}</span>
                    <span className={cn("badge", level.badge)}>{level.label}</span>
                    <span className="w-12 text-right text-sm font-semibold text-slate-700">
                      {Math.round(t.accuracy)}%
                    </span>
                    {t.level !== "strong" && (
                      <button className="btn-secondary btn-sm" onClick={() => onPractice(t.topic)} disabled={busy}>
                        Practice
                      </button>
                    )}
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className={cn("h-full rounded-full transition-all duration-500", level.bar)}
                      style={{ width: `${Math.max(t.accuracy, 2)}%` }}
                    />
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    {t.correct}/{t.answered} correct · {t.questions} question{t.questions > 1 ? "s" : ""}
                    {t.last_practiced ? ` · last practised ${timeAgo(t.last_practiced)}` : ""}
                  </p>
                </li>
              );
            })}
          </ul>
        </>
      )}
    </div>
  );
}