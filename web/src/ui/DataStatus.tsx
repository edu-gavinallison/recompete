import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useEffect, useRef } from "react";
import { get, type SourceStatus, startSync } from "../lib/api";
import { ago, number } from "../lib/format";
import { Menu } from "./Menu";

export function useStatus() {
  return useQuery({
    queryKey: ["status"],
    queryFn: () => get<{ sources: SourceStatus[]; has_data: boolean }>("/api/status"),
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

/** Reload the lists once a source has finished updating, and as a first download comes in. */
export function useRefreshAfterSync() {
  const client = useQueryClient();
  const { data } = useStatus();
  const state = data?.sources.map((s) => (s.progress ? "busy" : (s.last_run?.finished ?? ""))).join();
  const before = useRef(state);
  useEffect(() => {
    if (before.current !== undefined && before.current !== state) {
      client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "status" });
    }
    before.current = state;
  }, [client, state]);
  const arriving = Boolean(data?.sources.some((s) => s.progress && !s.last_run?.last_success));
  useEffect(() => {
    if (!arriving) return;
    const lists = ["facets", "overview", "notices", "contracts", "timeline"];
    const reload = () => client.invalidateQueries({ predicate: (q) => lists.includes(q.queryKey[0] as string) });
    const timer = setInterval(reload, 20_000);
    return () => clearInterval(timer);
  }, [client, arriving]);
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
              {s.last_run.last_success ? "Last update failed." : "The download didn’t finish."} {s.last_run.message}
              {s.last_run.last_success && ` Showing data from ${ago(s.last_run.last_success)}.`}
            </span>
          ) : s.last_run?.status === "running" ? (
            <span className="quiet">Being updated in another window or terminal</span>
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
        ? `Updated ${ago(times[0])}`
        : "No data yet";

  return (
    <Menu title="Data" label={label} className={failed && !busy ? "status bad" : "status"}>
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

/** Until each source has been downloaded in full once, every list is missing records. */
export function Incomplete() {
  const { data } = useStatus();
  const sync = useSync();
  const missing = (data?.sources ?? []).filter((s) => !s.last_run?.last_success);
  if (!missing.length) return null;
  const names = missing.map((s) => s.label).join(" and ");
  const busy = missing.every((s) => s.progress || s.last_run?.status === "running");
  return (
    <div className="banner plain" role="status">
      <p>
        {busy
          ? `Still downloading ${names}. Lists fill in as it arrives.`
          : `The lists are incomplete: ${names} haven’t been downloaded in full.`}
      </p>
      {!busy && (
        <button
          type="button"
          className="button"
          disabled={sync.isPending}
          onClick={() => sync.mutate(missing.filter((s) => !s.progress).map((s) => s.key))}
        >
          Finish downloading
        </button>
      )}
    </div>
  );
}
