import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useEffect, useRef } from "react";
import { get, type SourceStatus, startSync } from "../lib/api";
import { ago, number } from "../lib/format";
import { Menu } from "./Menu";

export function useStatus() {
  return useQuery({
    queryKey: ["status"],
    queryFn: () => get<{ sources: SourceStatus[] }>("/api/status"),
    refetchInterval: (q) => (q.state.data?.sources.some((s) => s.progress) ? 1000 : 60_000),
  });
}

export function useSync() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (keys: string[]) => Promise.all(keys.map(startSync)),
    onSettled: () => client.invalidateQueries({ queryKey: ["status"] }),
  });
}

/** Reload the lists whenever a source finishes updating. */
export function useRefreshAfterSync() {
  const client = useQueryClient();
  const { data } = useStatus();
  const finished = data?.sources.map((s) => s.last_run?.finished ?? "").join();
  const before = useRef(finished);
  useEffect(() => {
    if (before.current !== undefined && before.current !== finished) {
      client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "status" });
    }
    before.current = finished;
  }, [client, finished]);
}

export function SourceList({ sources }: { sources: SourceStatus[] }) {
  return (
    <ul className="sources">
      {sources.map((s) => (
        <li key={s.key}>
          <strong>{s.label}</strong>
          {s.progress ? (
            <>
              <span className="quiet">{s.progress.message}</span>
              <progress value={s.progress.fraction ?? undefined} max={1} aria-label={s.label} />
            </>
          ) : s.last_run?.status === "failed" ? (
            <span className="problem">
              Last update failed. {s.last_run.message}
              {s.last_run.last_success && ` Showing data from ${ago(s.last_run.last_success)}.`}
            </span>
          ) : s.last_run?.last_success ? (
            <span className="quiet">
              Updated {ago(s.last_run.last_success)}. {number(s.last_run.added)} new,{" "}
              {number(s.last_run.changed)} changed.
            </span>
          ) : (
            <span className="quiet">Not downloaded yet</span>
          )}
        </li>
      ))}
    </ul>
  );
}

export function DataStatus() {
  const { data } = useStatus();
  const sync = useSync();
  const sources = data?.sources ?? [];
  const busy = sources.some((s) => s.progress);
  const failed = sources.some((s) => !s.progress && s.last_run?.status === "failed");
  const times = sources.flatMap((s) => s.last_run?.last_success ?? []).sort();
  const label: ReactNode = busy
    ? "Updating data"
    : failed
      ? "Update failed"
      : times.length
        ? <><span className="wide">Updated </span>{ago(times[0])}</>
        : "No data yet";

  return (
    <Menu title="Data" align="end" label={label} className={failed && !busy ? "status bad" : "status"}>
      <SourceList sources={sources} />
      <button
        type="button"
        className="button primary"
        disabled={busy || sync.isPending}
        onClick={() => sync.mutate(sources.map((s) => s.key))}
      >
        Update data
      </button>
      {sync.error && <p className="problem">{sync.error.message}</p>}
    </Menu>
  );
}
