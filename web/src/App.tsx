import { useQuery } from "@tanstack/react-query";
import { type Facets, get } from "./lib/api";
import { link } from "./lib/links";
import { useProfile } from "./lib/profile";
import { useUnsaved } from "./lib/unsaved";
import { useUrl } from "./lib/url";
import { Contracts } from "./screens/Contracts";
import { Notices } from "./screens/Notices";
import { Overview } from "./screens/Overview";
import { Company } from "./screens/Company";
import { DataStatus, Incomplete, SourceList, useRefreshAfterSync, useStatus, useSync } from "./ui/DataStatus";

const PAGES = [
  { path: "/", label: "Overview" },
  { path: "/opportunities", label: "Opportunities" },
  { path: "/recompetes", label: "Recompetes" },
  { path: "/company", label: "Company" },
];

function Welcome() {
  const { data } = useStatus();
  const sync = useSync();
  const sources = data?.sources ?? [];
  const busy = sources.some((s) => s.progress);
  return (
    <div className="page welcome">
      <h1>Download the public data to begin</h1>
      <p>
        Recompete keeps its own copy on this computer: every active notice on SAM.gov, and federal service
        contracts worth $25,000 or more that end within the next year. Notices take a minute or two. Contracts take
        about 30 minutes, and you can use the app while they arrive.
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
    </div>
  );
}

export function App() {
  const { path } = useUrl();
  useRefreshAfterSync();
  const unsaved = useUnsaved();
  const status = useStatus();
  const profile = useProfile();
  const facets = useQuery({ queryKey: ["facets"], queryFn: () => get<Facets>("/api/facets") });
  const active = PAGES.find((p) => p.path === path)?.path ?? "/";
  const noData = facets.data && !facets.data.notice_agencies.length && !facets.data.contract_agencies.length;

  return (
    <div className="app">
      <header className="side">
        <a className="brand" {...link("/")}>
          Recompete
        </a>
        <nav aria-label="Main">
          {PAGES.map((p) => (
            <a key={p.path} {...link(p.path)} aria-current={active === p.path ? "page" : undefined}>
              {p.label}
              {p.path === "/company" && unsaved && <small>Not saved</small>}
            </a>
          ))}
        </nav>
        <DataStatus />
      </header>
      <main key={active}>
        {status.error && <p className="banner">{status.error.message}</p>}
        {facets.data && !noData && <Incomplete />}
        {noData ? (
          <Welcome />
        ) : profile.isPending ? null : active === "/opportunities" ? (
          <Notices facets={facets.data} />
        ) : active === "/recompetes" ? (
          <Contracts facets={facets.data} />
        ) : active === "/company" ? (
          <Company />
        ) : (
          <Overview />
        )}
      </main>
    </div>
  );
}
