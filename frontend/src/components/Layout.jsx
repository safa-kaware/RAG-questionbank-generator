import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { motion } from "framer-motion";
import {
  Brain,
  ClipboardCheck,
  FolderOpen,
  History,
  Layers,
  LayoutDashboard,
  ListChecks,
  Menu,
  MessageSquareText,
  Settings,
  X,
} from "lucide-react";
import { api } from "../lib/api";
import { cn } from "../lib/utils";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/assistant", label: "AI Document Assistant", icon: MessageSquareText },
  { to: "/question-bank", label: "Question Bank", icon: ListChecks },
  { to: "/documents", label: "My Documents", icon: FolderOpen },
  { to: "/quizzes", label: "My Quizzes", icon: ClipboardCheck },
  { to: "/flashcards", label: "Flashcards", icon: Layers },
  { to: "/history", label: "History", icon: History },
  { to: "/settings", label: "Settings", icon: Settings },
];

function AiStatus() {
  const [s, setS] = useState(null);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const data = await api.get("/settings");
        if (alive) setS(data.ollama);
      } catch {
        if (alive) setS({ running: false, error: "Backend offline" });
      }
    };
    load();
    const timer = setInterval(load, 30000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);

  const cloud = s && s.provider === "gemini";
  const name = cloud ? "Gemini API" : "Ollama";

  let dot = "bg-slate-300";
  let text = "Checking AI status…";
  if (s) {
    if (s.running && s.llm_available && s.embed_available) {
      dot = "bg-emerald-500";
      text = `${name} ready · ${s.llm_model}`;
    } else if (s.running) {
      dot = "bg-amber-500";
      text = `${name}: model missing`;
    } else {
      dot = "bg-rose-500";
      text = s.error === "Backend offline" ? "Backend offline" : `${name} not reachable`;
    }
  }
  return (
    <div className="flex items-center gap-2 rounded-xl bg-slate-50 px-3 py-2 text-xs text-slate-600">
      <span className={cn("h-2 w-2 shrink-0 rounded-full", dot)} />
      <span className="truncate">{text}</span>
    </div>
  );
}

export default function Layout() {
  const [open, setOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    setOpen(false);
  }, [location.pathname]);

  return (
    <div className="min-h-screen">
      {open && (
        <div className="fixed inset-0 z-30 bg-slate-900/40 lg:hidden" onClick={() => setOpen(false)} />
      )}

      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform duration-200 lg:translate-x-0",
          open ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <div className="flex items-center justify-between px-5 py-5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-violet-600 text-white shadow">
              <Brain className="h-5 w-5" />
            </div>
            <div>
              <p className="text-base font-bold leading-tight text-slate-900">DocuMind AI</p>
              <p className="text-[11px] leading-tight text-slate-400">Study smarter, locally</p>
            </div>
          </div>
          <button className="text-slate-400 lg:hidden" onClick={() => setOpen(false)}>
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-indigo-50 text-indigo-700"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                )
              }
            >
              <Icon className="h-[18px] w-[18px]" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="p-3">
          <AiStatus />
        </div>
      </aside>

      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-slate-200 bg-white/80 px-4 py-3 backdrop-blur lg:hidden">
          <button onClick={() => setOpen(true)} className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100">
            <Menu className="h-5 w-5" />
          </button>
          <span className="font-bold text-slate-900">DocuMind AI</span>
        </header>

        <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
          <motion.div
            key={location.pathname}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.2 }}
          >
            <Outlet />
          </motion.div>
        </main>
      </div>
    </div>
  );
}