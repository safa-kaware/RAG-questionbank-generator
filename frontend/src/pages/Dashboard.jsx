import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  ClipboardCheck,
  FileText,
  FolderOpen,
  ListChecks,
  MessageSquareText,
  Sparkles,
  Trophy,
} from "lucide-react";
import { api } from "../lib/api";
import { timeAgo } from "../lib/utils";
import { useToast } from "../components/Toast";
import TopicPerformance from "../components/TopicPerformance";
import { ActivityList, EmptyState, ErrorBanner, PageHeader, Skeleton, StatCard, StatusBadge } from "../components/ui";

export default function Dashboard() {
  const toast = useToast();
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [error, setError] = useState("");
  const [practiceBusy, setPracticeBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [dash, topics] = await Promise.all([
        api.get("/dashboard"),
        api.get("/analytics/topics").catch(() => null),
      ]);
      setData(dash);
      setAnalytics(topics);
      setError("");
    } catch (e) {
      setError(e.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const practice = async (topic) => {
    setPracticeBusy(true);
    try {
      const quiz = await api.post("/analytics/weak-practice", { topic, limit: 10 });
      toast.success(`${quiz.title} ready with ${quiz.question_count} questions.`);
      navigate(`/quizzes/${quiz.id}`);
    } catch (e) {
      toast.error(e.message);
    } finally {
      setPracticeBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Welcome back 👋"
        subtitle="Upload your study material, ask questions, and turn it into a question bank."
      />

      {error && <ErrorBanner message={error} onRetry={load} />}

      {!data && !error && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-32" />
          ))}
        </div>
      )}

      {data && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              icon={FolderOpen}
              label="Documents uploaded"
              value={data.documents.total}
              hint={`${data.documents.ready} ready`}
              tone="indigo"
            />
            <StatCard
              icon={Sparkles}
              label="Questions generated"
              value={data.questions.total}
              hint={`${data.questions.saved} saved`}
              tone="violet"
            />
            <StatCard
              icon={ClipboardCheck}
              label="Quizzes attempted"
              value={data.attempts.total}
              hint={`${data.quizzes.total} quizzes created`}
              tone="emerald"
            />
            <StatCard
              icon={Trophy}
              label="Average quiz score"
              value={data.attempts.average_score === null ? "—" : `${data.attempts.average_score}%`}
              hint={`${data.flashcards.understood}/${data.flashcards.total} flashcards understood`}
              tone="amber"
            />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Link
              to="/assistant"
              className="group rounded-2xl bg-gradient-to-br from-indigo-600 to-violet-600 p-6 text-white shadow-sm transition-all hover:shadow-lg"
            >
              <MessageSquareText className="h-8 w-8 opacity-90" />
              <h3 className="mt-4 text-xl font-bold">AI Document Assistant</h3>
              <p className="mt-1 text-sm text-indigo-100">
                Ask questions and get answers with page and slide citations.
              </p>
              <span className="mt-4 inline-flex items-center gap-1 text-sm font-medium">
                Open assistant <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
              </span>
            </Link>
            <Link
              to="/question-bank"
              className="group rounded-2xl bg-gradient-to-br from-slate-800 to-slate-900 p-6 text-white shadow-sm transition-all hover:shadow-lg"
            >
              <ListChecks className="h-8 w-8 opacity-90" />
              <h3 className="mt-4 text-xl font-bold">Intelligent Question Bank</h3>
              <p className="mt-1 text-sm text-slate-300">
                Generate MCQs, flashcards and exam questions from your notes.
              </p>
              <span className="mt-4 inline-flex items-center gap-1 text-sm font-medium">
                Generate questions <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
              </span>
            </Link>
          </div>

          {analytics && <TopicPerformance analytics={analytics} busy={practiceBusy} onPractice={practice} />}

          <div className="grid gap-6 lg:grid-cols-2">
            <div className="card p-5">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="font-semibold text-slate-900">Recently uploaded</h3>
                <Link to="/documents" className="text-sm font-medium text-indigo-600 hover:underline">
                  View all
                </Link>
              </div>
              {data.recent_documents.length === 0 ? (
                <EmptyState
                  icon={FolderOpen}
                  title="No documents yet"
                  text="Upload your first study material to get started."
                  action={
                    <Link to="/documents" className="btn-primary">
                      Upload a document
                    </Link>
                  }
                />
              ) : (
                <ul className="divide-y divide-slate-100">
                  {data.recent_documents.map((d) => (
                    <li key={d.id} className="flex items-center gap-3 py-2.5">
                      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                        <FileText className="h-4 w-4" />
                      </div>
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium text-slate-800">{d.original_name}</p>
                        <p className="text-xs text-slate-400">{timeAgo(d.created_at)}</p>
                      </div>
                      <StatusBadge status={d.status} />
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="card p-5">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="font-semibold text-slate-900">Recent activity</h3>
                <Link to="/history" className="text-sm font-medium text-indigo-600 hover:underline">
                  View all
                </Link>
              </div>
              {data.recent_activity.length === 0 ? (
                <EmptyState icon={Sparkles} title="No activity yet" text="Your actions will show up here." />
              ) : (
                <ActivityList items={data.recent_activity} />
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}