import { useRef, useState } from "react";
import { UploadCloud } from "lucide-react";
import { uploadFiles } from "../lib/api";
import { cn } from "../lib/utils";
import { useToast } from "./Toast";
import { ProgressBar, Spinner } from "./ui";

const ALLOWED = [".pdf", ".pptx", ".docx", ".txt"];
const MAX_MB = 25;

export default function UploadZone({ onUploaded, compact = false }) {
  const toast = useToast();
  const inputRef = useRef(null);
  const [drag, setDrag] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);

  const handleFiles = async (fileList) => {
    const files = Array.from(fileList || []);
    if (!files.length) return;

    const valid = [];
    for (const file of files) {
      const ext = "." + file.name.split(".").pop().toLowerCase();
      if (!ALLOWED.includes(ext)) {
        toast.error(`${file.name}: unsupported type. Use PDF, PPTX, DOCX or TXT.`);
      } else if (file.size > MAX_MB * 1024 * 1024) {
        toast.error(`${file.name}: larger than ${MAX_MB} MB.`);
      } else {
        valid.push(file);
      }
    }
    if (!valid.length) return;

    setUploading(true);
    setProgress(0);
    try {
      const data = await uploadFiles(valid, setProgress);
      let accepted = 0;
      data.results.forEach((r) => {
        if (r.status === "accepted") accepted += 1;
        else if (r.status === "duplicate") toast.info(`${r.filename} was already uploaded.`);
        else toast.error(`${r.filename}: ${r.error}`);
      });
      if (accepted) {
        toast.success(`${accepted} file${accepted > 1 ? "s" : ""} uploaded. Processing started.`);
      }
      if (onUploaded) onUploaded();
    } catch (e) {
      toast.error(e.message);
    } finally {
      setUploading(false);
      setProgress(0);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={() => !uploading && inputRef.current && inputRef.current.click()}
      onKeyDown={(e) => e.key === "Enter" && !uploading && inputRef.current.click()}
      onDragOver={(e) => {
        e.preventDefault();
        setDrag(true);
      }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDrag(false);
        if (!uploading) handleFiles(e.dataTransfer.files);
      }}
      className={cn(
        "cursor-pointer rounded-2xl border-2 border-dashed text-center transition-all",
        compact ? "p-4" : "p-8",
        drag
          ? "border-indigo-400 bg-indigo-50"
          : "border-slate-300 bg-white hover:border-indigo-300 hover:bg-indigo-50/40"
      )}
    >
      <input
        ref={inputRef}
        type="file"
        multiple
        accept=".pdf,.pptx,.docx,.txt"
        className="hidden"
        onChange={(e) => handleFiles(e.target.files)}
      />
      {uploading ? (
        <div className="space-y-3">
          <div className="flex items-center justify-center gap-2 text-sm font-medium text-indigo-700">
            <Spinner /> Uploading… {progress}%
          </div>
          <ProgressBar value={progress} />
        </div>
      ) : (
        <>
          <UploadCloud className={cn("mx-auto text-indigo-500", compact ? "h-7 w-7" : "h-10 w-10")} />
          <p className={cn("mt-2 font-medium text-slate-700", compact ? "text-sm" : "text-base")}>
            Drag & drop files here, or <span className="text-indigo-600">browse</span>
          </p>
          <p className="mt-1 text-xs text-slate-400">PDF, PPTX, DOCX, TXT · up to {MAX_MB} MB each</p>
        </>
      )}
    </div>
  );
}