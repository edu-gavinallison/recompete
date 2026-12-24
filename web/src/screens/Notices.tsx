import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useCallback } from "react";
import { type Facets, get, type Notice, type NoticeRow, type Page } from "../lib/api";
import {
  daysUntil, dueLabel, formatDate, formatDeadline, money, shortDate, tidyName, tidyTitle,
} from "../lib/format";
import { useIndustries } from "../lib/profile";
import { SECTORS } from "../lib/sectors";
import { apiParams, useUrl } from "../lib/url";
import { PickMany, PickOne, SearchBox } from "../ui/Filters";
import { Fit, WhyItFits } from "../ui/Fit";
import { type Column, Facts, LoadProblem, Records, When } from "../ui/Records";
import { LinkedContracts } from "../ui/Linked";
import { Show, useShow } from "../ui/Show";

export const dueTone = (days: number) => (days <= 3 ? "soon" : days <= 10 ? "near" : "");

const setAside = (n: NoticeRow | Notice) =>
  n.set_aside
    .replace(/ \(FAR.*?\)/, "")
    .replace("Small Business Set Aside - Total", "Small business")
    .replace("Small Business Set Aside - Partial", "Partly small business")
    .replace("Service-Disabled Veteran-Owned Small Business (SDVOSB)", "Service-disabled veteran")
    .replace("SBA Certified Women-Owned Small Business (WOSB) Program", "Women-owned")
    .replace("Historically Underutilized Business (HUBZone)", "HUBZone")
    .replace(/ Set-Aside$/, "");

const Due = ({ notice: n }: { notice: NoticeRow | Notice }) => {
  if (!n.deadline) return <When date="No date" note={n.kind === "early" ? "Early notice" : ""} />;
  const days = daysUntil(n.deadline);
  return <When date={shortDate(n.deadline)} note={dueLabel(days)} tone={days < 0 ? "" : dueTone(days)} />;
};

const FIT: Column<NoticeRow> = { label: "Fit", width: "104px", cell: (n) => <Fit level={n.level} /> };
const COLUMNS: Column<NoticeRow>[] = [
  {
    label: "Opportunity",
    width: "minmax(220px, 1fr)",
    cell: (n) => (
      <span className="what">
        <span className="title">{tidyTitle(n.title)}</span>
        <small>{tidyName(n.subagency || n.agency)}</small>
      </span>
    ),
  },
  { label: "Notice", width: "150px", from: 1360, cell: (n) => n.type_label },
  { label: "Set aside for", width: "170px", from: 960, cell: (n) => setAside(n) || <span className="quiet">{n.kind === "open" ? "Anyone" : "Not stated"}</span> },
  { label: "Place", width: "150px", from: 1200, cell: (n) => place(n) || <span className="quiet">Not stated</span> },
  { label: "Due", width: "112px", end: true, cell: (n) => <Due notice={n} /> },
];

const place = (n: { city: string; state: string; country: string }) =>
  [tidyName(n.city), n.state, n.country === "USA" ? "" : n.country].filter(Boolean).join(", ");

const FIELD_NAMES: Record<string, string> = {
  title: "Title",
  type_label: "Notice type",
  deadline: "Deadline",
  set_aside: "Set-aside",
  naics: "Industry code",
  description: "Description",
};

export function Notices({ facets }: { facets?: Facets }) {
  const { params, update } = useUrl();
  const { fit, hasProfile } = useShow();
  const query = apiParams(params, "show");
  if (fit) query.set("fit", String(fit));
  const sort = params.get("sort") ?? (fit ? "fit" : "deadline");
  query.set("sort", sort);
  const list = useQuery({
    queryKey: ["notices", query.toString()],
    queryFn: () => get<Page<NoticeRow>>("/api/notices", query),
    placeholderData: keepPreviousData,
  });
  const filter = useCallback(
    (changes: Record<string, string | string[] | null>) => update({ ...changes, page: null, id: null }),
    [update],
  );
  const search = useCallback((q: string) => update({ q, page: null, id: null }, true), [update]);
  const stage = params.get("stage") ?? "live";

  return (
    <>
      <div className="pagehead listing">
        <h1>Opportunities</h1>
        <Show />
      </div>
      <div className="filters">
        <SearchBox value={params.get("q") ?? ""} label="Search notices" onChange={search} />
        <PickOne
          name="Stage"
          value={stage}
          options={[
            ["live", "Open and early"],
            ["open", "Open for bids"],
            ["early", "Early notices"],
            ["award", "Awarded"],
            ["all", "All stages"],
          ]}
          onChange={(v) => filter({ stage: v === "live" ? null : v, due_within: null })}
        />
        <PickMany
          name="Agency"
          choices={facets?.notice_agencies ?? []}
          selected={params.getAll("agency")}
          format={tidyName}
          onChange={(agency) => filter({ agency })}
        />
        <PickMany
          name="Industry"
          choices={SECTORS}
          selected={params.getAll("naics")}
          onChange={(naics) => filter({ naics })}
        />
        <PickMany
          name="Set-aside"
          choices={facets?.set_asides ?? []}
          selected={params.getAll("set_aside")}
          onChange={(set_aside) => filter({ set_aside })}
        />
        <PickMany
          name="State"
          choices={facets?.notice_states ?? []}
          selected={params.getAll("state")}
          onChange={(state) => filter({ state })}
        />
        {(stage === "open" || stage === "live") && (
          <PickOne
            name="Deadline"
            value={params.get("due_within") ?? ""}
            options={[
              ["", "Any deadline"],
              ["7", "Due in 7 days"],
              ["14", "Due in 14 days"],
              ["30", "Due in 30 days"],
            ]}
            onChange={(due_within) => filter({ due_within })}
          />
        )}
      </div>
      <Records
        items={list.data?.items}
        total={list.data?.total ?? 0}
        pageSize={list.data?.page_size ?? 50}
        loading={list.isPlaceholderData}
        error={list.error}
        onRetry={() => list.refetch()}
        noun={["notice", "notices"]}
        sort={
          <PickOne
            name="Sort"
            value={sort}
            options={[
              ...(fit ? ([["fit", "Best fit"]] as [string, string][]) : []),
              ["deadline", "Soonest deadline"],
              ["newest", "Newest first"],
            ]}
            onChange={(v) => filter({ sort: v === (fit ? "fit" : "deadline") ? null : v })}
          />
        }
        empty={
          <div className="message">
            <h2>No notices match</h2>
            <p>
              {hasProfile && fit
                ? "Remove a filter, or choose “Include possible” above to see looser matches."
                : "Remove a filter to see more."}
              {params.has("state") && " Most notices don’t state a place, so the state filter hides them."}
            </p>
            <button type="button" className="button" onClick={() => (window.location.href = "/opportunities")}>
              Clear filters
            </button>
          </div>
        }
        columns={fit ? [FIT, ...COLUMNS] : COLUMNS}
        compact={(n) => <Compact notice={n} />}
        detail={(id) => <Detail id={id} />}
      />
    </>
  );
}

function Compact({ notice: n }: { notice: NoticeRow }) {
  return (
    <>
      <span className="what">
        <span className="title">{tidyTitle(n.title)}</span>
        <small>{tidyName(n.subagency || n.agency)}</small>
        {n.level && <Fit level={n.level} />}
      </span>
      <Due notice={n} />
    </>
  );
}

function Detail({ id }: { id: string }) {
  const { update } = useUrl();
  const { data: n, error, refetch } = useQuery({
    queryKey: ["notice", id],
    queryFn: () => get<Notice>(`/api/notices/${encodeURIComponent(id)}`),
  });
  const { data: industries } = useIndustries();
  if (error) return <LoadProblem what="This notice" error={error} onRetry={() => refetch()} />;
  if (!n) return <div className="message">Loading</div>;
  return (
    <article>
      <div className="heading">
        <h1>{tidyTitle(n.title)}</h1>
        <p className="quiet">{tidyName(n.agency)}</p>
      </div>
      <Facts
        className="key"
        items={[
          ["Due", <Due key="due" notice={n} />],
          ["Set aside for", setAside(n) || (n.kind === "open" ? "Anyone can bid" : "Not stated")],
          ["Place of work", place(n) || "Not stated"],
          ["Notice", n.type_label],
        ]}
      />
      <WhyItFits level={n.level} reasons={n.reasons} source="title" />
      <LinkedContracts contracts={n.contracts} />
      <div className="actions">
        <a className="button primary" href={n.url} target="_blank" rel="noreferrer">
          Open on SAM.gov
        </a>
        {n.contact_email && (
          <a className="button" href={`mailto:${n.contact_email}`}>
            Email the contact
          </a>
        )}
      </div>
      <div className="reading-columns">
        <div className="reading-main">
          {n.changes.length > 0 && (
            <section>
              <h2>Changes since you first downloaded it</h2>
              <ul className="history">
                {n.changes.map((c, i) => (
                  <li key={i}>
                    <strong>{FIELD_NAMES[c.field] ?? c.field}</strong>{" "}
                    {c.field === "description" ? (
                      "was rewritten"
                    ) : (
                      <>
                        changed from {(c.field === "deadline" ? formatDeadline(c.old) : c.old) || "blank"} to{" "}
                        {(c.field === "deadline" ? formatDeadline(c.new) : c.new) || "blank"}
                      </>
                    )}{" "}
                    <span className="quiet">{formatDate(c.at)}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}
          <section>
            <h2>Description</h2>
            {n.description ? (
              <p className="prose">{n.description}</p>
            ) : (
              <p className="quiet">
                The agency didn’t include a description. Check the attachments on SAM.gov.
              </p>
            )}
          </section>
        </div>
        <aside>
          <h2>Details</h2>
          <Facts
            items={[
              ["Exact deadline", n.deadline && formatDeadline(n.deadline)],
              ["Posted", formatDate(n.posted)],
              ["Solicitation", n.solicitation],
              ["Buying office", [n.subagency, n.office].filter(Boolean).map(tidyName).join(", ")],
              ["Industry", n.naics && `${industries?.[n.naics] ?? "Industry"} (${n.naics})`],
              ["Service code", n.psc],
              ["Awarded to", n.awardee],
              ["Award value", n.award_amount ? money(n.award_amount) : ""],
              [
                "Contact",
                (n.contact_name || n.contact_email || n.contact_phone) && (
                  <>
                    {[n.contact_name, n.contact_email, n.contact_phone].filter(Boolean).map((line) => (
                      <span className="contact" key={line}>
                        {line}
                      </span>
                    ))}
                  </>
                ),
              ],
            ]}
          />
          {n.versions.length > 0 && (
            <>
              <h2>Earlier and related notices</h2>
              <ul className="history">
                {n.versions.map((v) => (
                  <li key={v.id}>
                    <button type="button" className="link" onClick={() => update({ id: v.id })}>
                      {v.type_label}
                    </button>{" "}
                    <span className="quiet">{formatDate(v.posted)}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </aside>
      </div>
    </article>
  );
}
