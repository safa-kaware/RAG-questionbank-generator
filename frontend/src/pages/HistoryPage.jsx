import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { History, MessageSquareText, Trash2, Trophy } from "lucide-react";
import { api } from "../lib/api";
import { cn, timeAgo } from "../lib/utils";
import { useToast } from "../components/Toast";
import { ActivityList, EmptyState, ErrorBanner, PageHeader, Skeleton } from "../components/ui";

const TABS = [
  { id: "conversations", label: "Conversations" },
  { id: "attempts", label: "Quiz attempts" },
  { id: "activity", label: "Activity" },
];

export default function HistoryPage() {
  const toast = useToast();
  const navigate = useNavigate();
  const [tab, setTab] = useState("conversations");
  const [data, setData] = useState({ conversations: [], attempts: [], activity: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const [c, a, act] = await Promise.all([
        api.get("/conversations"),
        api.get("/attempts"),
        api.get("/activity?limit=100"),
      ]);
      setData({ conversations: c.conversations, attempts: a.attempts, activity: act.activity });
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

  const removeConversation = async (c) => {
    if (!window.confirm(`Delete the conversation "${c.title}"?`)) return;
    try {
      await api.del(`/conversations/${c.id}`);
      if (localStorage.getItem("documind_convo") === String(c.id)) localStorage.removeItem("documind_convo");
      toast.success("Conversation deleted.");
      load();
    } catch (e) {
      toast.error(e.message);
    }
  };

  return (
    <div>
      <PageHeader title="History" subtitle="Your past conversations, quiz attempts, and activity." />

      <div className="mb-5 inline-flex rounded-xl bg-slate-100 p-1">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={cn(
              "rounded-lg px-4 py-1.5 text-sm font-medium transition-all",
              tab === t.id ? "bg-white text-indigo-700 shadow-sm" : "text-slate-600 hover:text-slate-900"
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {loading && <Skeleton className="h-48" />}

      {!loading && tab === "conversations" &&
        (data.conversations.length === 0 ? (
          <EmptyState
            icon={MessageSquareText}
            title="No conversations yet"
            text="Ask the assistant a question to start one."
            action={<Link to="/assistant" className="btn-primary">Open assistant</Link>}
          />
        ) : (
          <div className="card divide-y divide-slate-100">
            {data.conversations.map((c) => (
              <div key={c.id} className="flex items-center gap-4 px-4 py-3">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                  <MessageSquareText className="h-4 w-4" />
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-800">{c.title}</p>
                  <p className="text-xs text-slate-400">
                    {c.message_count} messages · {timeAgo(c.updated_at)}
                  </p>
                </div>
                <button className="btn-secondary btn-sm" onClick={() => navigate(`/assistant?c=${c.id}`)}>
                  Open
                </button>
                <button className="btn-danger btn-sm" onClick={() => removeConversation(c)}>
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        ))}

      {!loading && tab === "attempts" &&
        (data.attempts.length === 0 ? (
          <EmptyState
            icon={Trophy}
            title="No quiz attempts yet"
            text="Take a quiz to see your scores here."
            action={<Link to="/quizzes" className="btn-primary">Go to quizzes</Link>}
          />
        ) : (
          <div className="card divide-y divide-slate-100">
            {data.attempts.map((a) => (
              <Link key={a.id} to={`/attempts/${a.id}`} className="flex items-center gap-4 px-4 py-3 transition-colors hover:bg-slate-50">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-amber-50 text-amber-600">
                  <Trophy className="h-4 w-4" />
                </div>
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
        ))}

      {!loading && tab === "activity" &&
        (data.activity.length === 0 ? (
          <EmptyState icon={History} title="No activity yet" text="Your actions will be listed here." />
        ) : (
          <div className="card px-4 py-2">
            <ActivityList items={data.activity} />
          </div>
        ))}
    </div>
  );
}