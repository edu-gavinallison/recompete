import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useCallback } from "react";
import { type Contract, type ContractRow, type Facets, get, type Month, type Page } from "../lib/api";
import {
  daysUntil, endLabel, formatDate, localDate, money, monthEnd, renewalSignal, tidyName,
} from "../lib/format";
import { SECTORS } from "../lib/sectors";
import { apiParams, useUrl } from "../lib/url";
import { PickMany, PickOne, SearchBox } from "../ui/Filters";
import { Facts, Split } from "../ui/Split";
import { Stub } from "../ui/Stub";
import { Timeline } from "../ui/Timeline";

const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

export function Contracts({ facets }: { facets?: Facets }) {
  const { params, update } = useUrl();
  const month = params.get("month");
  const query = apiParams(params, "month");
  // Start from today unless a month is picked; past months stay on the timeline.
  query.set("ends_from", month ? `${month}-01` : today());
  if (month) query.set("ends_to", monthEnd(month));

  const list = useQuery({
    queryKey: ["contracts", query.toString()],
    queryFn: () => get<Page<ContractRow>>("/api/contracts", query),
    placeholderData: keepPreviousData,
  });
  const shape = apiParams(params, "month", "page", "sort");
  const timeline = useQuery({
    queryKey: ["timeline", shape.toString()],
    queryFn: () => get<Month[]>("/api/contracts/timeline", shape),
    placeholderData: keepPreviousData,
  });
  const filter = useCallback(
    (changes: Record<string, string | string[] | null>) => update({ ...changes, page: null, id: null }),
    [update],
  );
  const search = useCallback((q: string) => update({ q, page: null, id: null }, true), [update]);

  return (
    <>
      <div className="filters">
        <SearchBox value={params.get("q") ?? ""} label="Search contracts and companies" onChange={search} />
        <PickMany
          name="Agency"
          choices={facets?.contract_agencies ?? []}
          selected={params.getAll("agency")}
          onChange={(agency) => filter({ agency })}
        />
        <PickMany
          name="Industry"
          choices={SECTORS}
          selected={params.getAll("naics")}
          onChange={(naics) => filter({ naics })}
        />
        <PickMany
          name="State"
          choices={facets?.contract_states ?? []}
          selected={params.getAll("state")}
          onChange={(state) => filter({ state })}
        />
        <PickOne
          name="Value"
          value={params.get("max_amount") ?? (params.get("min_amount") ? `${params.get("min_amount")}+` : "")}
          options={[
            ["", "Any value"],
            ["5000000", "Under $5M"],
            ["5000000+", "$5M and up"],
            ["25000000+", "$25M and up"],
            ["100000000+", "$100M and up"],
          ]}
          onChange={(v) =>
            filter({
              min_amount: v.endsWith("+") ? v.slice(0, -1) : null,
              max_amount: v && !v.endsWith("+") ? v : null,
            })
          }
        />
      </div>
      {timeline.data && timeline.data.length > 0 && (
        <Timeline months={timeline.data} selected={month} onSelect={(m) => filter({ month: m })} />
      )}
      <Split
        items={list.data?.items}
        total={list.data?.total ?? 0}
        pageSize={list.data?.page_size ?? 50}
        loading={list.isPlaceholderData}
        error={list.error}
        onRetry={() => list.refetch()}
        noun={month ? ["contract", "contracts"] : ["contract still running", "contracts still running"]}
        sort={
          <PickOne
            name="Sort"
            value={params.get("sort") ?? "ending"}
            options={[
              ["ending", "Ending soonest"],
              ["value", "Highest value"],
            ]}
            onChange={(v) => filter({ sort: v === "ending" ? null : v })}
          />
        }
        empty={
          <div className="message">
            <h2>No contracts match</h2>
            <p>Remove a filter or pick another month to see more.</p>
            <button type="button" className="button" onClick={() => (window.location.href = "/recompetes")}>
              Clear filters
            </button>
          </div>
        }
        row={(c) => <Row contract={c} />}
        detail={(id) => <Detail id={id} />}
      />
    </>
  );
}

function Row({ contract: c }: { contract: ContractRow }) {
  return (
    <>
      <Stub date={c.end_date} soon={30} near={90} />
      <span className="body">
        <span className="title split-title">
          <span>{tidyName(c.incumbent) || "Company not listed"}</span>
          <span className="amount">{money(c.amount)}</span>
        </span>
        <span className="line what">{c.excerpt || c.psc_label}</span>
        <span className="line quiet">
          <span>{endLabel(daysUntil(c.end_date))}</span>
          <span>{c.subagency || c.agency}</span>
          {c.state && <span>{c.state}</span>}
        </span>
      </span>
    </>
  );
}

function Term({ contract: c }: { contract: Contract }) {
  if (!c.start_date) return null;
  const start = localDate(c.start_date).getTime();
  const end = localDate(c.end_date).getTime();
  const share = end > start ? Math.min(1, Math.max(0, (Date.now() - start) / (end - start))) : 1;
  return (
    <div className="term">
      <div className="termbar" aria-hidden="true">
        <span style={{ width: `${share * 100}%` }} />
      </div>
      <p>
        <span>{formatDate(c.start_date)}</span>
        <strong>{endLabel(daysUntil(c.end_date))}</strong>
        <span>{formatDate(c.end_date)}</span>
      </p>
      {daysUntil(c.end_date) >= 0 && (
        <p className="quiet">
          Unused option years can push this date back. USAspending lists them under the contract’s dates.
        </p>
      )}
    </div>
  );
}

function Detail({ id }: { id: string }) {
  const { data: c, error, refetch } = useQuery({
    queryKey: ["contract", id],
    queryFn: () => get<Contract>(`/api/contracts/${encodeURIComponent(id)}`),
  });
  if (error) {
    return (
      <div className="message" role="alert">
        <h2>This contract didn’t load</h2>
        <p>{error.message}</p>
        <button type="button" className="button" onClick={() => refetch()}>
          Try again
        </button>
      </div>
    );
  }
  if (!c) return <div className="message">Loading</div>;
  const signal = renewalSignal(c.end_date, c.last_modified);
  const paidByOther = c.funding_agency && c.funding_agency !== c.agency;
  return (
    <article>
      <h1>{tidyName(c.incumbent) || "Company not listed"}</h1>
      <p className="lede">
        {money(c.amount)} with {c.subagency || c.agency}
      </p>
      <Term contract={c} />
      {signal && <p className="note">{signal}.</p>}
      <a className="button primary" href={c.url} target="_blank" rel="noreferrer">
        Open on USAspending
      </a>
      <Facts
        items={[
          ["Contract number", c.award_id],
          ["Awarded by", [c.agency, c.subagency !== c.agency && c.subagency].filter(Boolean).join(", ")],
          [
            "Paid for by",
            paidByOther &&
              [c.funding_agency, c.funding_subagency !== c.funding_agency && c.funding_subagency]
                .filter(Boolean)
                .join(", "),
          ],
          ["Contract type", tidyName(c.award_type)],
          ["Place of work", c.state || "Not stated"],
          ["Industry", c.naics && `${tidyName(c.naics_label)} (${c.naics})`],
          ["Service", c.psc && `${tidyName(c.psc_label)} (${c.psc})`],
          ["Last edited", formatDate(c.last_modified)],
        ]}
      />
      <section>
        <h2>Description</h2>
        <p className="prose">{c.description || "No description was published."}</p>
      </section>
    </article>
  );
}
