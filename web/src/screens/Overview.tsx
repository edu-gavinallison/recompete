import { useQuery } from "@tanstack/react-query";
import { get, type NoticeRow, type Overview as Data } from "../lib/api";
import { daysUntil, dueLabel, money, number, shortDate, tidyName, tidyTitle } from "../lib/format";
import { link } from "../lib/links";
import { stateName, statusLabel, useIndustries, useProfile } from "../lib/profile";
import { navigate } from "../lib/url";
import { DataStatus } from "../ui/DataStatus";
import { Fit } from "../ui/Fit";
import { LoadProblem, When } from "../ui/Records";
import { Timeline } from "../ui/Timeline";
import { dueTone } from "./Notices";

export function Overview() {
  const { data: profile } = useProfile();
  const { data, error, refetch } = useQuery({
    queryKey: ["overview"],
    queryFn: () => get<Data>("/api/overview"),
    enabled: Boolean(profile),
  });

  if (!profile) {
    return (
      <div className="page welcome">
        <h1>Tell Recompete what your company does</h1>
        <p>
          Give it a website, a capability statement or a few keywords. It finds the open bids and expiring
          contracts that fit, and you can change what it looks for at any time.
        </p>
        <div className="actions">
          <a className="button primary" {...link("/company")}>
            Set up your company
          </a>
          <a className="button" {...link("/opportunities")}>
            Browse everything
          </a>
        </div>
      </div>
    );
  }
  if (error) return <LoadProblem what="Your overview" error={error} onRetry={() => refetch()} />;
  if (!data) return <div className="message">Loading</div>;

  const peak = Math.max(1, ...data.agencies.map((a) => a.amount ?? 0));
  return (
    <div className="page overview">
      <div className="pagehead">
        <h1>{profile.name || "Your company"}</h1>
        <div className="phonestatus">
          <DataStatus />
        </div>
      </div>

      <section className="panel lead">
        <div className="panelhead">
          <h2>Open for bids</h2>
          <a {...link("/opportunities?stage=open")}>See all</a>
        </div>
        <div className="figures">
          <Figure value={number(data.open)} label={data.open === 1 ? "notice fits you" : "notices fit you"} big />
          <Figure value={number(data.due_soon)} label="due within 7 days" />
          <Figure value={number(data.open_new)} label="posted this week" />
          <Figure value={number(data.early)} label="early notices" to="/opportunities?stage=early" />
        </div>
        {data.closing.length ? (
          <ul className="brief">
            {data.closing.map((n) => (
              <Closing key={n.id} notice={n} />
            ))}
          </ul>
        ) : (
          <p className="quiet pad">
            Nothing open fits right now. New notices arrive every day
            {data.recompetes.count > 0 && ", and the contracts below come up for bid later"}.
          </p>
        )}
      </section>

      <Searching />

      <section className="panel">
        <div className="panelhead">
          <h2>Contracts ending in the next 12 months</h2>
          <a {...link("/recompetes")}>See all</a>
        </div>
        {data.months.length ? (
          <Timeline
            months={data.months}
            selected={null}
            height={180}
            onSelect={(month) => navigate(`/recompetes?month=${month}`)}
          />
        ) : (
          <p className="quiet pad">No contracts ending in the next 12 months fit your company.</p>
        )}
      </section>

      <section className="panel">
        <div className="panelhead">
          <h2>Who pays for this work</h2>
        </div>
        <ul className="ranked">
          {data.agencies.map((a) => (
            <li key={a.value}>
              <a {...link(`/recompetes?agency=${encodeURIComponent(a.value)}`)}>
                <span className="name">{tidyName(a.value)}</span>
                <span className="amount">{money(a.amount ?? 0)}</span>
                <span className="track">
                  <span style={{ width: `${((a.amount ?? 0) / peak) * 100}%` }} />
                </span>
              </a>
            </li>
          ))}
          {!data.agencies.length && <li className="quiet pad">No matching contracts yet.</li>}
        </ul>
      </section>
    </div>
  );
}

function Figure(props: { value: string; label: string; big?: boolean; to?: string }) {
  const content = (
    <>
      <strong>{props.value}</strong> <span>{props.label}</span>
    </>
  );
  const className = props.big ? "figure big" : "figure";
  return props.to ? (
    <a className={className} {...link(props.to)}>
      {content}
    </a>
  ) : (
    <p className={className}>{content}</p>
  );
}

function Closing({ notice: n }: { notice: NoticeRow }) {
  const days = daysUntil(n.deadline);
  return (
    <li>
      <a {...link(`/opportunities?stage=open&sort=deadline&id=${encodeURIComponent(n.id)}`)}>
        <When date={shortDate(n.deadline)} note={dueLabel(days)} tone={dueTone(days)} />
        <span className="what">
          <span className="title">{tidyTitle(n.title)}</span>
          <small>{tidyName(n.subagency || n.agency)}</small>
        </span>
        <Fit level={n.level} />
      </a>
    </li>
  );
}

/** What drives every number on this screen, with the way to change it. */
function Searching() {
  const { data: p } = useProfile();
  const { data: industries } = useIndustries();
  if (!p) return null;
  const shown = p.keywords.slice(0, 8);
  const rows: [string, string][] = [
    [
      "Work",
      shown.join(", ") + (p.keywords.length > shown.length ? ` and ${p.keywords.length - shown.length} more` : ""),
    ],
    ["Industries", p.naics.map((c) => industries?.[c] ?? c).join("; ")],
    ["Bidding as", p.statuses.map(statusLabel).join(", ") || "Not stated, so every set-aside shows"],
    ["Places", p.states.map(stateName).join(", ") || "Anywhere in the US and abroad"],
    [
      "Contract size",
      p.min_value !== null && p.max_value !== null
        ? `${money(p.min_value)} to ${money(p.max_value)}`
        : p.min_value !== null
          ? `${money(p.min_value)} and up`
          : p.max_value !== null
            ? `Up to ${money(p.max_value)}`
            : "Any",
    ],
  ];
  return (
    <section className="panel">
      <div className="panelhead">
        <h2>What this searches for</h2>
        <a {...link("/company")}>Change</a>
      </div>
      <dl className="stacked">
        {rows
          .filter(([, value]) => value)
          .map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
      </dl>
    </section>
  );
}
