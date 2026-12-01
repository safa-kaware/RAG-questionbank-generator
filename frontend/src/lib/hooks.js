import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

// Loads documents and keeps polling while any are still processing.
export function useDocuments() {
  const [docs, setDocs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const data = await api.get("/documents");
      setDocs(data.documents);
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

  const processing = docs.some((d) => d.status === "processing");
  useEffect(() => {
    if (!processing) return undefined;
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, [processing, load]);

  return { docs, loading, error, reload: load };
}