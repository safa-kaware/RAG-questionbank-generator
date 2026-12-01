import { useState } from "react";
import { motion } from "framer-motion";
import {
  BookOpen,
  Bookmark,
  BookmarkCheck,
  CheckCircle2,
  Eye,
  EyeOff,
  RefreshCw,
  Trash2,
} from "lucide-react";
import { cn } from "../lib/utils";
import { DifficultyBadge, FormattedText, Spinner, TypeBadge } from "./ui";

const ANSWER_LABEL = {
  short: "Expected answer",
  long: "Model answer (10 points with examples)",
  fill_blank: "Answer",
  important: "Model answer (10 points with examples)",
  flashcard: "Back of card",
};

const POINT_TYPES = ["long", "important"];

function splitExample(text) {
  const idx = text.search(/\bExamples?:\s*/i);
  if (idx === -1) return [text.trim(), ""];
  const main = text.slice(0, idx).trim();
  const example = text.slice(idx).replace(/^Examples?:\s*/i, "").trim();
  return [main, example];
}

function AnswerPoints({ text }) {
  const lines = (text || "")
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean);

  return (
    <div className="space-y-3">
      {lines.map((line, i) => {
        const match = line.match(/^(\d+)[.)]\s+(.*)$/);
        const num = match ? match[1] : null;
        const body = match ? match[2] : line;
        const [main, example] = splitExample(body);
        const colon = main.indexOf(":");
        const hasHeading = colon > 0 && colon <= 60;
        const heading = hasHeading ? main.slice(0, colon) : "";
        const rest = hasHeading ? main.slice(colon + 1).trim() : main;

        return (
          <div key={i} className="flex gap-3">
            {num && (
              <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-indigo-100 text-xs font-semibold text-indigo-700">
                {num}
              </span>
            )}
            <div className="min-w-0 flex-1 text-sm leading-relaxed text-slate-800">
              <p>
                {heading && <strong className="font-semibold text-slate-900">{heading}: </strong>}
                {rest}
              </p>
              {example && (
                <p className="mt-1 rounded-lg bg-indigo-50 px-2.5 py-1.5 text-[13px] text-indigo-900">
                  <span className="font-semibold">Example: </span>
                  {example}
                </p>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}

export default function QuestionCard({ q, index, busy, onToggleSave, onRegenerate, onDelete }) {
  const [show, setShow] = useState(true);
  const choice = q.options && q.options.length > 0;
  const pointStyle = POINT_TYPES.includes(q.question_type);

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className={cn("card p-5 transition-shadow hover:shadow-md", busy && "opacity-60")}
    >
      <div className="mb-3 flex flex-wrap items-center gap-2">
        {index !== undefined && (
          <span className="flex h-6 w-6 items-center justify-center rounded-lg bg-slate-100 text-xs font-semibold text-slate-600">
            {index + 1}
          </span>
        )}
        <TypeBadge type={q.question_type} />
        <DifficultyBadge difficulty={q.difficulty} />
        {q.topic && <span className="badge bg-slate-100 text-slate-600">{q.topic}</span>}
        {q.is_saved && q.question_type !== "flashcard" && (
          <span className="badge bg-violet-50 text-violet-700">Saved</span>
        )}
      </div>

      <p className="whitespace-pre-wrap text-[15px] font-medium leading-relaxed text-slate-900">
        {q.question_text}
      </p>

      {choice && (
        <div className="mt-3 space-y-2">
          {q.options.map((o) => {
            const correct = show && o.is_correct;
            return (
              <div
                key={o.label}
                className={cn(
                  "flex items-start gap-3 rounded-xl border px-3 py-2 text-sm",
                  correct
                    ? "border-emerald-300 bg-emerald-50 text-emerald-900"
                    : "border-slate-200 text-slate-700"
                )}
              >
                <span
                  className={cn(
                    "mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-md text-xs font-semibold",
                    correct ? "bg-emerald-600 text-white" : "bg-slate-100 text-slate-600"
                  )}
                >
                  {o.label}
                </span>
                <span className="flex-1">{o.text}</span>
                {correct && <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />}
              </div>
            );
          })}
        </div>
      )}

      {show && !choice && q.answer_text && (
        <div className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50/60 p-3">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-emerald-700">
            {ANSWER_LABEL[q.question_type] || "Answer"}
          </p>
          {pointStyle ? (
            <AnswerPoints text={q.answer_text} />
          ) : (
            <FormattedText text={q.answer_text} className="text-slate-800" />
          )}
        </div>
      )}

      {show && q.keywords && q.keywords.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          <span className="text-xs font-semibold uppercase tracking-wide text-slate-400">Keywords</span>
          {q.keywords.map((k) => (
            <span key={k} className="badge bg-indigo-50 text-indigo-700">
              {k}
            </span>
          ))}
        </div>
      )}

      {show && q.key_points && q.key_points.length > 0 && (
        <div className="mt-3">
          <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
            Points to include
          </p>
          <FormattedText text={q.key_points.map((p) => `- ${p}`).join("\n")} className="text-slate-700" />
        </div>
      )}

      {show && q.explanation && (
        <p className="mt-3 rounded-xl bg-slate-50 p-3 text-sm text-slate-600">
          <span className="font-semibold text-slate-700">Explanation: </span>
          {q.explanation}
        </p>
      )}

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
        <span className="flex items-center gap-1.5 text-xs text-slate-400">
          <BookOpen className="h-3.5 w-3.5" />
          {q.source_ref || "Source not available"}
        </span>
        <div className="flex flex-wrap gap-1.5">
          <button className="btn-ghost btn-sm" onClick={() => setShow((s) => !s)}>
            {show ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
            {show ? "Hide answer" : "Show answer"}
          </button>
          {q.question_type !== "flashcard" && onToggleSave && (
            <button className="btn-secondary btn-sm" disabled={busy} onClick={() => onToggleSave(q)}>
              {q.is_saved ? <BookmarkCheck className="h-3.5 w-3.5" /> : <Bookmark className="h-3.5 w-3.5" />}
              {q.is_saved ? "Unsave" : "Save"}
            </button>
          )}
          {onRegenerate && (
            <button className="btn-secondary btn-sm" disabled={busy} onClick={() => onRegenerate(q)}>
              {busy ? <Spinner className="h-3.5 w-3.5" /> : <RefreshCw className="h-3.5 w-3.5" />}
              Regenerate
            </button>
          )}
          {onDelete && (
            <button className="btn-danger btn-sm" disabled={busy} onClick={() => onDelete(q)}>
              <Trash2 className="h-3.5 w-3.5" /> Delete
            </button>
          )}
        </div>
      </div>
    </motion.div>
  );
}