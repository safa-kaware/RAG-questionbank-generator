import { FileText, FolderOpen, RefreshCw, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import { useDocuments } from "../lib/hooks";
import { docUnit, formatBytes, formatDate } from "../lib/utils";
import { useToast } from "../components/Toast";
import UploadZone from "../components/UploadZone";
import { EmptyState, ErrorBanner, PageHeader, ProgressBar, Skeleton, StatusBadge } from "../components/ui";

export default function Documents() {
  const toast = useToast();
  const { docs, loading, error, reload } = useDocuments();

  const reprocess = async (doc) => {
    try {
      await api.post(`/documents/${doc.id}/reprocess`);
      toast.info(`Reprocessing ${doc.original_name}…`);
      reload();
    } catch (e) {
      toast.error(e.message);
    }
  };

  const remove = async (doc) => {
    if (!window.confirm(`Delete "${doc.original_name}"? Saved questions and flashcards from it are kept.`)) return;
    try {
      await api.del(`/documents/${doc.id}`);
      toast.success("Document deleted.");
      reload();
    } catch (e) {
      toast.error(e.message);
    }
  };

  return (
    <div>
      <PageHeader title="My Documents" subtitle="Everything you've uploaded. Documents are processed locally on your machine." />
      <UploadZone onUploaded={reload} />

      <div className="mt-6 space-y-3">
        {error && <ErrorBanner message={error} onRetry={reload} />}
        {loading && [0, 1, 2].map((i) => <Skeleton key={i} className="h-20" />)}
        {!loading && !error && docs.length === 0 && (
          <EmptyState icon={FolderOpen} title="No documents yet" text="Upload a PDF, PPTX, DOCX or TXT file to begin." />
        )}
        {docs.map((d) => (
          <div key={d.id} className="card p-4 transition-shadow hover:shadow-md">
            <div className="flex flex-wrap items-center gap-4">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                <FileText className="h-5 w-5" />
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium text-slate-900">{d.original_name}</p>
                <p className="text-xs text-slate-400">
                  {d.file_type.toUpperCase()} · {formatBytes(d.file_size)}
                  {d.status === "ready" && ` · ${d.page_count} ${docUnit(d.file_type)} · ${d.chunk_count} chunks · ${d.topics.length} topics`}
                  {` · ${formatDate(d.created_at)}`}
                </p>
              </div>
              <StatusBadge status={d.status} />
              <div className="flex gap-1.5">
                {d.status !== "processing" && (
                  <button className="btn-secondary btn-sm" onClick={() => reprocess(d)}>
                    <RefreshCw className="h-3.5 w-3.5" /> Reprocess
                  </button>
                )}
                <button className="btn-danger btn-sm" disabled={d.status === "processing"} onClick={() => remove(d)}>
                  <Trash2 className="h-3.5 w-3.5" /> Delete
                </button>
              </div>
            </div>
            {d.status === "processing" && (
              <div className="mt-3">
                <div className="mb-1 flex justify-between text-xs text-slate-500">
                  <span>{d.progress ? d.progress.stage : "Starting…"}</span>
                  <span>{d.progress ? `${d.progress.percent}%` : ""}</span>
                </div>
                <ProgressBar value={d.progress ? d.progress.percent : 2} />
              </div>
            )}
            {d.status === "failed" && d.error_message && (
              <p className="mt-3 rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{d.error_message}</p>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}