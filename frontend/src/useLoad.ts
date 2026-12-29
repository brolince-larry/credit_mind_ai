import { useCallback, useEffect, useRef, useState } from "react";

// What has been loaded since sign-in, so going back to a page shows it at once while it refreshes.
// Kept in memory only, and emptied at sign-out: the next person must not see it.
const seen = new Map<string, unknown>();
let session = 0;

export function forgetLoaded() {
  seen.clear();
  session += 1; // an answer still on its way belongs to whoever just left
}

/**
 * Load data for a page; a slow earlier answer never replaces a newer one.
 * The key names what is loaded, and must differ between kinds of data: "loan:123", not "123".
 */
export function useLoad<T>(load: () => Promise<T>, key: string) {
  const [data, setData] = useState<T | undefined>(() => seen.get(key) as T | undefined);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const latest = useRef(0);
  const loader = useRef(load);
  loader.current = load;
  const name = useRef(key);
  name.current = key;

  const reload = useCallback(async () => {
    const mine = ++latest.current;
    const wanted = name.current;
    const signedInAs = session;
    if (seen.has(wanted)) setData(seen.get(wanted) as T);
    setLoading(true);
    try {
      const result = await loader.current();
      if (signedInAs === session) seen.set(wanted, result);
      if (mine === latest.current) { setData(result); setError(""); }
    } catch (problem) {
      seen.delete(wanted); // do not offer again what can no longer be read
      if (mine === latest.current) setError((problem as Error).message);
    } finally {
      if (mine === latest.current) setLoading(false);
    }
  }, []);

  useEffect(() => { void reload(); }, [key, reload]);
  return { data, error, loading, reload };
}
