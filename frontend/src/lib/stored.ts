import { useCallback, useEffect, useState } from "react";

/**
 * State remembered in this browser. Starts from `initial` (so server and first client render
 * agree), then loads the saved value; `merge` lets a newer app version add fields safely.
 */
export function useStoredState<T>(
  key: string,
  initial: T,
  merge: (saved: unknown, initial: T) => T = (saved) => saved as T,
): [T, (next: T | ((prev: T) => T)) => void, boolean] {
  const [value, setValue] = useState<T>(initial);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    try {
      const raw = localStorage.getItem(key);
      if (raw !== null) setValue(merge(JSON.parse(raw), initial));
    } catch {
      /* private mode or corrupt value: keep the default */
    }
    setReady(true);
    // `initial`/`merge` are constants of the caller; load once per key.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  const set = useCallback(
    (next: T | ((prev: T) => T)) =>
      setValue((prev) => {
        const resolved = typeof next === "function" ? (next as (p: T) => T)(prev) : next;
        try {
          localStorage.setItem(key, JSON.stringify(resolved));
        } catch {
          /* storage unavailable: the choice just won't persist */
        }
        return resolved;
      }),
    [key],
  );
  return [value, set, ready];
}
