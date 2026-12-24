import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useCallback } from "react";
import { type Facets, get, type Notice, type NoticeRow, type Page } from "../lib/api";
import {
  daysUntil, dueLabel, formatDate, formatDeadline, money, tidyName, tidyTitle,
} from "../lib/format";
import { SECTORS } from "../lib/sectors";
import { apiParams, useUrl } from "../lib/url";
import { PickMany, PickOne, SearchBox } from "../ui/Filters";
import { Facts, Split } from "../ui/Split";
import { Stub } from "../ui/Stub";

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
  const query = apiParams(params);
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
  const stage = params.get("stage") ?? "open";

  return (
    <>
      <div className="filters">
        <SearchBox value={params.get("q") ?? ""} label="Search notices" onChange={search} />
        <PickOne
          name="Stage"
          value={stage}
          options={[
            ["open", "Open for bids"],
            ["early", "Early notices"],
            ["award", "Awarded"],
            ["all", "All stages"],
          ]}
          onChange={(v) => filter({ stage: v === "open" ? null : v, due_within: null })}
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
        {stage === "open" && (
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
      <Split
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
            value={params.get("sort") ?? "deadline"}
            options={[
              ["deadline", "Soonest deadline"],
              ["newest", "Newest first"],
            ]}
            onChange={(v) => filter({ sort: v === "deadline" ? null : v })}
          />
        }
        empty={
          <div className="message">
            <h2>No notices match</h2>
            <p>
              Remove a filter to see more.
              {params.has("state") && " Most notices don’t state a place, so the state filter hides them."}
            </p>
            <button type="button" className="button" onClick={() => (window.location.href = "/")}>
              Clear filters
            </button>
          </div>
        }
        row={(n) => <Row notice={n} />}
        detail={(id) => <Detail id={id} />}
      />
    </>
  );
}

function Row({ notice: n }: { notice: NoticeRow }) {
  const days = n.deadline ? daysUntil(n.deadline) : null;
  return (
    <>
      <Stub date={n.deadline} soon={3} near={10} />
      <span className="body">
        <span className="title">{tidyTitle(n.title)}</span>
        <span className="line">{tidyName(n.subagency || n.agency)}</span>
        <span className="line quiet">
          {days !== null && <span>{dueLabel(days)}</span>}
          {n.set_aside && <span className="tag">{n.set_aside.replace(/ \(FAR.*?\)/, "")}</span>}
          {place(n) && <span>{place(n)}</span>}
        </span>
      </span>
    </>
  );
}

function Detail({ id }: { id: string }) {
  const { update } = useUrl();
  const { data: n, error, refetch } = useQuery({
    queryKey: ["notice", id],
    queryFn: () => get<Notice>(`/api/notices/${encodeURIComponent(id)}`),
  });
  if (error) {
    return (
      <div className="message" role="alert">
        <h2>This notice didn’t load</h2>
        <p>{error.message}</p>
        <button type="button" className="button" onClick={() => refetch()}>
          Try again
        </button>
      </div>
    );
  }
  if (!n) return <div className="message">Loading</div>;
  return (
    <article>
      <h1>{tidyTitle(n.title)}</h1>
      <p className="lede">{tidyName(n.agency)}</p>
      <a className="button primary" href={n.url} target="_blank" rel="noreferrer">
        Open on SAM.gov
      </a>
      <Facts
        items={[
          ["Deadline", n.deadline && `${formatDeadline(n.deadline)}`],
          ["Notice type", n.type_label],
          ["Set-aside", n.set_aside || (n.kind === "open" ? "None stated" : "")],
          ["Solicitation", n.solicitation],
          ["Posted", formatDate(n.posted)],
          ["Place of work", place(n) || "Not stated"],
          ["Buying office", [n.subagency, n.office].filter(Boolean).map(tidyName).join(", ")],
          ["Industry code", n.naics],
          ["Product or service code", n.psc],
          ["Awarded to", n.awardee],
          ["Award value", n.award_amount ? money(n.award_amount) : ""],
          [
            "Contact",
            (n.contact_name || n.contact_email) && (
              <>
                {n.contact_name}
                {n.contact_email && (
                  <>
                    {" "}
                    <a href={`mailto:${n.contact_email}`}>{n.contact_email}</a>
                  </>
                )}{" "}
                {n.contact_phone}
              </>
            ),
          ],
        ]}
      />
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
          <p className="quiet">The agency didn’t include a description. Check the attachments on SAM.gov.</p>
        )}
      </section>
      {n.versions.length > 0 && (
        <section>
          <h2>Other notices for this solicitation</h2>
          <ul className="history">
            {n.versions.map((v) => (
              <li key={v.id}>
                <button type="button" className="link" onClick={() => update({ id: v.id })}>
                  {v.type_label}
                </button>{" "}
                <span className="quiet">posted {formatDate(v.posted)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </article>
  );
}
