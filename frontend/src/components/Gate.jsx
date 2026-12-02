import { useCallback, useEffect, useState } from "react";
import { Brain, KeyRound, RefreshCw, ShieldAlert } from "lucide-react";
import { getAccessKey, pingServer, setAccessKey } from "../lib/api";
import { Spinner } from "./ui";

const NOTICE_KEY = "documind_notice_ok";

function Shell({ children }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-4">
      <div className="card w-full max-w-md p-8 text-center">
        <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-600 to-violet-600 text-white shadow">
          <Brain className="h-7 w-7" />
        </div>
        <h1 className="text-xl font-bold text-slate-900">DocuMind AI</h1>
        {children}
      </div>
    </div>
  );
}

// Handles the free server waking up, the access-key login, and the demo notice.
export default function Gate({ children }) {
  const [phase, setPhase] = useState("connecting");
  const [info, setInfo] = useState(null);
  const [slow, setSlow] = useState(false);
  const [keyInput, setKeyInput] = useState(getAccessKey());
  const [loginError, setLoginError] = useState("");
  const [checking, setChecking] = useState(false);
  const [noticeOk, setNoticeOk] = useState(() => {
    try {
      return sessionStorage.getItem(NOTICE_KEY) === "1";
    } catch {
      return false;
    }
  });

  const connect = useCallback(async () => {
    setPhase("connecting");
    setSlow(false);
    try {
      const data = await pingServer();
      setInfo(data);
      setPhase(data.auth_required && !data.authorized ? "login" : "ready");
    } catch {
      setPhase("error");
    }
  }, []);

  useEffect(() => {
    connect();
  }, [connect]);

  useEffect(() => {
    if (phase !== "connecting") return undefined;
    const timer = setTimeout(() => setSlow(true), 4000);
    return () => clearTimeout(timer);
  }, [phase]);

  useEffect(() => {
    const onAuthRequired = () => {
      setAccessKey("");
      setKeyInput("");
      setLoginError("Your access key was not accepted. Please enter it again.");
      setPhase("login");
    };
    window.addEventListener("documind-auth-required", onAuthRequired);
    return () => window.removeEventListener("documind-auth-required", onAuthRequired);
  }, []);

  const submit = async (e) => {
    e.preventDefault();
    const value = keyInput.trim();
    if (!value) return;
    setChecking(true);
    setLoginError("");
    setAccessKey(value);
    try {
      const data = await pingServer();
      setInfo(data);
      if (data.authorized) {
        setPhase("ready");
      } else {
        setAccessKey("");
        setLoginError("That access key is not correct.");
      }
    } catch {
      setLoginError("Could not reach the server. Please try again.");
    } finally {
      setChecking(false);
    }
  };

  const acceptNotice = () => {
    try {
      sessionStorage.setItem(NOTICE_KEY, "1");
    } catch {
      /* ignore */
    }
    setNoticeOk(true);
  };

  if (phase === "connecting") {
    return (
      <Shell>
        <div className="mt-6 flex items-center justify-center gap-2 text-sm font-medium text-indigo-700">
          <Spinner /> Connecting to the server…
        </div>
        {slow && (
          <p className="mt-3 text-sm text-slate-500">
            The free server was asleep and is waking up. This can take up to a minute. Thanks for your patience!
          </p>
        )}
      </Shell>
    );
  }

  if (phase === "error") {
    return (
      <Shell>
        <ShieldAlert className="mx-auto mt-6 h-8 w-8 text-rose-500" />
        <p className="mt-2 text-sm text-slate-600">
          Cannot reach the server right now. If it is the free demo, it may still be starting up.
        </p>
        <button className="btn-primary mt-5" onClick={connect}>
          <RefreshCw className="h-4 w-4" /> Try again
        </button>
      </Shell>
    );
  }

  if (phase === "login") {
    return (
      <Shell>
        <p className="mt-2 text-sm text-slate-500">This demo is protected. Enter the access key you were given.</p>
        <form onSubmit={submit} className="mt-5 space-y-3 text-left">
          <label className="label" htmlFor="access-key">
            Access key
          </label>
          <input
            id="access-key"
            type="password"
            autoFocus
            className="input"
            value={keyInput}
            onChange={(e) => setKeyInput(e.target.value)}
            placeholder="Enter access key"
          />
          {loginError && <p className="text-sm text-rose-600">{loginError}</p>}
          <button className="btn-primary w-full" type="submit" disabled={checking || !keyInput.trim()}>
            {checking ? <Spinner /> : <KeyRound className="h-4 w-4" />} Continue
          </button>
        </form>
      </Shell>
    );
  }

  const showNotice = info && info.provider && info.provider !== "ollama" && !noticeOk;
  return (
    <>
      {children}
      {showNotice && (
        <div className="fixed inset-0 z-[200] flex items-center justify-center bg-slate-900/50 p-4">
          <div className="card w-full max-w-md p-6">
            <h2 className="text-lg font-bold text-slate-900">Public demo: please read</h2>
            <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-slate-600">
              <li>This is a shared workspace. Other visitors can see uploaded documents.</li>
              <li>Please do not upload personal or confidential files.</li>
              <li>Data is cleared whenever the free server goes to sleep.</li>
              <li>
                Answers are generated by Groq&apos;s cloud API, so the text of your questions and documents is sent to
                Groq.
              </li>
              <li>Run it locally with Ollama for a fully private version.</li>
            </ul>
            <button className="btn-primary mt-5 w-full" onClick={acceptNotice}>
              I understand
            </button>
          </div>
        </div>
      )}
    </>
  );
}