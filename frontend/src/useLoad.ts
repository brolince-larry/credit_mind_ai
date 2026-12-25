import { useCallback, useEffect, useRef, useState } from "react";

/** Load data for a page; a slow earlier answer never replaces a newer one. */
export function useLoad<T>(load: () => Promise<T>, key: string) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const latest = useRef(0);
  const loader = useRef(load);
  loader.current = load;

  const reload = useCallback(async () => {
    const mine = ++latest.current;
    setLoading(true);
    try {
      const result = await loader.current();
      if (mine === latest.current) { setData(result); setError(""); }
    } catch (problem) {
      if (mine === latest.current) setError((problem as Error).message);
    } finally {
      if (mine === latest.current) setLoading(false);
    }
  }, []);

  useEffect(() => { void reload(); }, [key, reload]);
  return { data, error, loading, reload };
}
