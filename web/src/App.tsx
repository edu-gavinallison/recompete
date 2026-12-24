import { useQuery } from "@tanstack/react-query";
import type { MouseEvent } from "react";
import { type Facets, get } from "./lib/api";
import { navigate, useUrl } from "./lib/url";
import { Contracts } from "./screens/Contracts";
import { Notices } from "./screens/Notices";
import { DataStatus, SourceList, useRefreshAfterSync, useStatus, useSync } from "./ui/DataStatus";

const TABS = [
  { path: "/", label: "Open now" },
  { path: "/recompetes", label: "Recompetes" },
];

function Welcome() {
  const { data } = useStatus();
  const sync = useSync();
  const sources = data?.sources ?? [];
  const busy = sources.some((s) => s.progress);
  return (
    <main className="welcome">
      <h1>See the contract before the bid notice</h1>
      <p>
        Recompete downloads two public datasets to this computer: every active notice on SAM.gov, and the
        larger federal service contracts that end within the next year. Notices take a minute or two. Contracts
        take 10 minutes or more, and you can browse while they arrive.
      </p>
      <SourceList sources={sources} />
      <button
        type="button"
        className="button primary"
        disabled={busy || sync.isPending}
        onClick={() => sync.mutate(sources.map((s) => s.key))}
      >
        {busy ? "Downloading" : "Download the data"}
      </button>
      {sync.error && <p className="problem">{sync.error.message}</p>}
    </main>
  );
}

export function App() {
  const { path } = useUrl();
  useRefreshAfterSync();
  const status = useStatus();
  const facets = useQuery({ queryKey: ["facets"], queryFn: () => get<Facets>("/api/facets") });
  const active = path === "/recompetes" ? "/recompetes" : "/";
  const go = (e: MouseEvent, to: string) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey) return;
    e.preventDefault();
    navigate(to);
  };
  const noData = facets.data && !facets.data.notice_agencies.length && !facets.data.contract_agencies.length;

  return (
    <div className="app">
      <header>
        <a className="brand" href="/" onClick={(e) => go(e, "/")}>
          Recompete
        </a>
        <nav aria-label="Main">
          {TABS.map((t) => (
            <a
              key={t.path}
              href={t.path}
              aria-current={active === t.path ? "page" : undefined}
              onClick={(e) => go(e, t.path)}
            >
              {t.label}
            </a>
          ))}
        </nav>
        <DataStatus />
      </header>
      {noData ? (
        <Welcome />
      ) : (
        <main key={active}>
          {status.error && <p className="banner">{status.error.message}</p>}
          {active === "/recompetes" ? <Contracts facets={facets.data} /> : <Notices facets={facets.data} />}
        </main>
      )}
    </div>
  );
}
