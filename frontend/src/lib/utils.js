export function cn(...classes) {
  return classes.filter(Boolean).join(" ");
}

export function parseDate(value) {
  if (!value) return null;
  const iso = value.includes("T") ? value : value.replace(" ", "T") + "Z";
  const d = new Date(iso);
  return isNaN(d.getTime()) ? null : d;
}

export function formatDate(value) {
  const d = parseDate(value);
  return d
    ? d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })
    : "";
}

export function timeAgo(value) {
  const d = parseDate(value);
  if (!d) return "";
  const seconds = Math.floor((Date.now() - d.getTime()) / 1000);
  if (seconds < 60) return "just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days} d ago`;
  return formatDate(value);
}

export function formatBytes(n) {
  if (!n) return "0 B";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

export function docUnit(fileType) {
  if (fileType === "pptx") return "slides";
  if (fileType === "pdf") return "pages";
  return "sections";
}

export const QUESTION_TYPES = [
  { id: "mcq", label: "MCQs" },
  { id: "short", label: "Short answer" },
  { id: "long", label: "Long answer" },
  { id: "true_false", label: "True / False" },
  { id: "fill_blank", label: "Fill in the blanks" },
  { id: "important", label: "Important questions" },
  { id: "flashcard", label: "Flashcards" },
];

export const DIFFICULTIES = [
  { id: "easy", label: "Easy" },
  { id: "medium", label: "Medium" },
  { id: "hard", label: "Hard" },
];

export function typeLabel(id) {
  const found = QUESTION_TYPES.find((t) => t.id === id);
  return found ? found.label : id;
}

export function isGradable(q) {
  return q.question_type === "mcq" || q.question_type === "true_false";
}