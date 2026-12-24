import { useCallback, useMemo, useSyncExternalStore } from "react";

/** Screens and filters live in the address, so Back works and views can be bookmarked. */
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  window.addEventListener("popstate", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("popstate", listener);
  };
}

export function navigate(to: string, replace = false) {
  window.history[replace ? "replaceState" : "pushState"](null, "", to);
  for (const listener of listeners) listener();
}

export type Changes = Record<string, string | string[] | null>;

export function useUrl() {
  const href = useSyncExternalStore(subscribe, () => location.pathname + location.search);
  const { path, params } = useMemo(() => {
    const url = new URL(href, location.origin);
    return { path: url.pathname, params: url.searchParams };
  }, [href]);

  const update = useCallback((changes: Changes, replace = false) => {
    const next = new URLSearchParams(location.search);
    for (const [key, value] of Object.entries(changes)) {
      next.delete(key);
      for (const v of Array.isArray(value) ? value : [value]) if (v) next.append(key, v);
    }
    navigate(location.pathname + (next.size ? `?${next}` : ""), replace);
  }, []);

  return { path, params, update };
}

/** The current filters without the parts that only affect the screen. */
export function apiParams(params: URLSearchParams, ...skip: string[]) {
  const next = new URLSearchParams(params);
  for (const key of ["id", ...skip]) next.delete(key);
  return next;
}
