import {
  AlertCircle,
  CheckCircle2,
  ClipboardCheck,
  FileUp,
  Info,
  Loader2,
  MessageSquareText,
  RefreshCw,
  Sparkles,
  Trash2,
  Trophy,
  Bookmark,
} from "lucide-react";
import { cn, timeAgo, typeLabel } from "../lib/utils";

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Skeleton({ className }) {
  return <div className={cn("animate-pulse rounded-xl bg-slate-200/70", className)} />;
}

export function Spinner({ className }) {
  return <Loader2 className={cn("h-4 w-4 animate-spin", className)} />;
}

export function ProgressBar({ value }) {
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
      <div
        className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 transition-all duration-300"
        style={{ width: `${Math.max(0, Math.min(100, value))}%` }}
      />
    </div>
  );
}

export function EmptyState({ icon: Icon = Info, title, text, action }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white/60 px-6 py-12 text-center">
      <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
        <Icon className="h-6 w-6" />
      </div>
      <h3 className="text-base font-semibold text-slate-800">{title}</h3>
      {text && <p className="mt-1 max-w-sm text-sm text-slate-500">{text}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorBanner({ message, onRetry }) {
  return (
    <div className="flex items-start gap-3 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
      <p className="flex-1">{message}</p>
      {onRetry && (
        <button onClick={onRetry} className="btn-secondary btn-sm">
          <RefreshCw className="h-3.5 w-3.5" /> Retry
        </button>
      )}
    </div>
  );
}

const TONES = {
  indigo: "bg-indigo-50 text-indigo-600",
  violet: "bg-violet-50 text-violet-600",
  emerald: "bg-emerald-50 text-emerald-600",
  amber: "bg-amber-50 text-amber-600",
};

export function StatCard({ icon: Icon, label, value, hint, tone = "indigo" }) {
  return (
    <div className="card p-5 transition-shadow hover:shadow-md">
      <div className={cn("mb-3 flex h-10 w-10 items-center justify-center rounded-xl", TONES[tone])}>
        <Icon className="h-5 w-5" />
      </div>
      <p className="text-2xl font-bold text-slate-900">{value}</p>
      <p className="text-sm font-medium text-slate-600">{label}</p>
      {hint && <p className="mt-0.5 text-xs text-slate-400">{hint}</p>}
    </div>
  );
}

const STATUS_STYLES = {
  ready: "bg-emerald-50 text-emerald-700",
  processing: "bg-amber-50 text-amber-700",
  failed: "bg-rose-50 text-rose-700",
};

export function StatusBadge({ status }) {
  return (
    <span className={cn("badge", STATUS_STYLES[status] || "bg-slate-100 text-slate-600")}>
      {status === "processing" && <Spinner className="h-3 w-3" />}
      {status}
    </span>
  );
}

const DIFF_STYLES = {
  easy: "bg-emerald-50 text-emerald-700",
  medium: "bg-amber-50 text-amber-700",
  hard: "bg-rose-50 text-rose-700",
};

export function DifficultyBadge({ difficulty }) {
  return <span className={cn("badge capitalize", DIFF_STYLES[difficulty])}>{difficulty}</span>;
}

export function TypeBadge({ type }) {
  return <span className="badge bg-indigo-50 text-indigo-700">{typeLabel(type)}</span>;
}

function inline(text) {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4 ? (
      <strong key={i} className="font-semibold">
        {part.slice(2, -2)}
      </strong>
    ) : (
      part
    )
  );
}

// Minimal renderer: bullets, bold and line breaks.
export function FormattedText({ text, className }) {
  const lines = (text || "").split("\n");
  return (
    <div className={cn("space-y-1.5 text-sm leading-relaxed", className)}>
      {lines.map((line, i) => {
        if (!line.trim()) return <div key={i} className="h-1" />;
        const bullet = line.match(/^\s*[-*•]\s+(.*)$/);
        if (bullet) {
          return (
            <div key={i} className="flex gap-2 pl-1">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-indigo-400" />
              <span>{inline(bullet[1])}</span>
            </div>
          );
        }
        return <p key={i}>{inline(line)}</p>;
      })}
    </div>
  );
}

const ACTIVITY_ICONS = {
  upload: FileUp,
  processed: CheckCircle2,
  chat: MessageSquareText,
  generate: Sparkles,
  regenerate: RefreshCw,
  save: Bookmark,
  quiz_created: ClipboardCheck,
  quiz_completed: Trophy,
  delete: Trash2,
};

export function ActivityList({ items }) {
  return (
    <ul className="divide-y divide-slate-100">
      {items.map((a) => {
        const Icon = ACTIVITY_ICONS[a.kind] || Info;
        return (
          <li key={a.id} className="flex items-center gap-3 py-2.5">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-500">
              <Icon className="h-4 w-4" />
            </div>
            <p className="min-w-0 flex-1 truncate text-sm text-slate-700">{a.description}</p>
            <span className="shrink-0 text-xs text-slate-400">{timeAgo(a.created_at)}</span>
          </li>
        );
      })}
    </ul>
  );
}