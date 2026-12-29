import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useCallback } from "react";
import { type Contract, type ContractFacets, type ContractRow, get, type Month, type Page } from "../lib/api";
import {
  calm, daysUntil, endLabel, formatDate, localDate, money, monthEnd, renewalSignal, shortDate, tidyName,
  underLarger,
} from "../lib/format";
import { SECTORS } from "../lib/sectors";
import { apiParams, navigate, useUrl } from "../lib/url";
import { Hidden, Nothing } from "../ui/Hidden";
import { PickMany, PickOne, SearchBox } from "../ui/Filters";
import { Fit, WhyItFits } from "../ui/Fit";
import { Grading } from "../ui/Grading";
import { type Column, Facts, LoadProblem, Records, When } from "../ui/Records";
import { LinkedNotices } from "../ui/Linked";
import { Show, useShow } from "../ui/Show";
import { Timeline } from "../ui/Timeline";

const work = (c: ContractRow) => calm(c.excerpt) || tidyName(c.psc_label) || "No description published";
const holder = (c: ContractRow | Contract) => tidyName(c.incumbent) || "Company not listed";
const Ends = ({ contract: c }: { contract: ContractRow | Contract }) => {
  const days = daysUntil(c.end_date);
  return <When date={shortDate(c.end_date)} note={endLabel(days)} tone={days >= 0 && days <= 30 ? "near" : ""} />;
};

const Larger = ({ contract: c }: { contract: ContractRow }) => {
  const larger = underLarger(c.award_type);
  return larger && <small>{larger.label}</small>;
};

/** Left out when the filter is on, since every row would say it. */
function ReplacementOut({ contract: c }: { contract: ContractRow }) {
  const { params } = useUrl();
  if (!c.replacement_out || params.has("replacement")) return null;
  return <small className="linked">Possible replacement is out</small>;
}

const FIT: Column<ContractRow> = { label: "Fit", width: "104px", cell: (c) => <Fit level={c.level} /> };
const COLUMNS: Column<ContractRow>[] = [
  {
    label: "Work",
    width: "minmax(220px, 1.6fr)",
    cell: (c) => (
      <span className="what">
        <span className="title">{work(c)}</span>
        <small>{c.subagency || c.agency}</small>
        <Larger contract={c} />
        <ReplacementOut contract={c} />
      </span>
    ),
  },
  { label: "Held by", width: "minmax(0, 1fr)", from: 960, cell: (c) => holder(c) },
  { label: "Place", width: "84px", from: 1100, cell: (c) => c.state || <span className="quiet">Not stated</span> },
  { label: "Value", width: "88px", end: true, cell: (c) => money(c.amount) },
  { label: "Ends", width: "132px", end: true, cell: (c) => <Ends contract={c} /> },
];

const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

export function Contracts() {
  const { params, update } = useUrl();
  const month = params.get("month");
  const { fit } = useShow();
  const sort = params.get("sort") ?? (fit ? "fit" : "ending");
  const query = apiParams(params, "month", "show");
  query.set("sort", sort);
  if (fit) query.set("fit", String(fit));
  // Start from today unless a month is picked; past months stay on the timeline.
  query.set("ends_from", month ? `${month}-01` : today());
  if (month) query.set("ends_to", monthEnd(month));

  const list = useQuery({
    queryKey: ["contracts", query.toString()],
    queryFn: () => get<Page<ContractRow>>("/api/contracts", query),
    placeholderData: keepPreviousData,
  });
  const shape = apiParams(params, "month", "page", "sort", "show");
  if (fit) shape.set("fit", String(fit));
  const timeline = useQuery({
    queryKey: ["timeline", shape.toString()],
    queryFn: () => get<Month[]>("/api/contracts/timeline", shape),
    placeholderData: keepPreviousData,
  });
  const listed = new URLSearchParams([...query].filter(([key]) => ["fit", "ends_from", "ends_to"].includes(key)));
  const { data: facets } = useQuery({
    queryKey: ["facets", "contracts", listed.toString()],
    queryFn: () => get<ContractFacets>("/api/facets/contracts", listed),
    placeholderData: keepPreviousData,
  });
  const filter = useCallback(
    (changes: Record<string, string | string[] | null>) => update({ ...changes, page: null, id: null }),
    [update],
  );
  const search = useCallback((q: string) => update({ q, page: null, id: null }, true), [update]);

  return (
    <>
      <div className="pagehead listing">
        <h1>Recompetes</h1>
        <Grading />
        <Show />
      </div>
      <div className="filters">
        <SearchBox value={params.get("q") ?? ""} label="Search contracts and companies" onChange={search} />
        <PickMany
          name="Agency"
          choices={facets?.agencies ?? []}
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
          choices={facets?.states ?? []}
          selected={params.getAll("state")}
          onChange={(state) => filter({ state })}
        />
        <PickOne
          name="Value"
          value={params.get("max_amount") ?? (params.get("min_amount") ? `${params.get("min_amount")}+` : "")}
          options={[
            ["", "Any value"],
            ["250000", "Under $250K"],
            ["1000000", "Under $1M"],
            ["1000000+", "$1M and up"],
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
        <PickOne
          name="Replacement"
          value={params.get("replacement") ?? ""}
          options={[
            ["", "Replacement out or not"],
            ["true", "Replacement may be out"],
          ]}
          onChange={(replacement) => filter({ replacement })}
        />
      </div>
      {timeline.data && timeline.data.length > 0 && !params.has("id") && (
        <Timeline months={timeline.data} selected={month} onSelect={(m) => filter({ month: m })} />
      )}
      <Records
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
            value={sort}
            options={[
              ...(fit ? ([["fit", "Best fit"]] as [string, string][]) : []),
              ["ending", "Ending soonest"],
              ["value", "Highest value"],
            ]}
            onChange={(v) => filter({ sort: v === (fit ? "fit" : "ending") ? null : v })}
          />
        }
        hidden={<Hidden found={list.data} />}
        empty={
          <Nothing
            title="No contracts match"
            found={list.data}
            tip={month ? "You can also pick another month." : undefined}
            onClear={() => navigate("/recompetes")}
          />
        }
        columns={fit ? [FIT, ...COLUMNS] : COLUMNS}
        compact={(c) => <Compact contract={c} />}
        detail={(id) => <Detail id={id} />}
      />
    </>
  );
}

function Compact({ contract: c }: { contract: ContractRow }) {
  return (
    <>
      <span className="what">
        <span className="title">{work(c)}</span>
        <small>
          {holder(c)}, {money(c.amount)}
        </small>
        <Larger contract={c} />
        <ReplacementOut contract={c} />
        {c.level && <Fit level={c.level} />}
      </span>
      <Ends contract={c} />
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
  if (error) return <LoadProblem what="This contract" error={error} onRetry={() => refetch()} />;
  if (!c) return <div className="message">Loading</div>;
  const signal = renewalSignal(c.end_date, c.last_modified, c.agency);
  const larger = underLarger(c.award_type);
  const paidByOther = c.funding_agency && c.funding_agency !== c.agency;
  const both = (one: string, two: string) => [one, two !== one && two].filter(Boolean).join(", ");
  return (
    <article>
      <div className="heading">
        <h1 className="long">{calm(c.description) || tidyName(c.psc_label)}</h1>
        <p className="quiet">{both(c.agency, c.subagency)}</p>
      </div>
      <Facts
        className="key"
        items={[
          ["Held by", holder(c)],
          ["Value so far", money(c.amount)],
          ["Place of work", c.state || "Not stated"],
        ]}
      />
      <Term contract={c} />
      {signal && <p className="note">{signal}.</p>}
      {larger && <p className="note">{larger.note}</p>}
      <WhyItFits level={c.level} reasons={c.reasons} grade={c.grade} source="description" />
      <LinkedNotices notices={c.notices} holder={holder(c)} />
      <div className="actions">
        <a className="button primary" href={c.url} target="_blank" rel="noreferrer">
          Open on USAspending
        </a>
      </div>
      <section>
        <h2>Details</h2>
        <Facts
          items={[
            ["Contract number", c.award_id],
            ["Paid for by", paidByOther && both(c.funding_agency, c.funding_subagency)],
            ["Contract type", tidyName(c.award_type)],
            ["Industry", c.naics && `${tidyName(c.naics_label)} (${c.naics})`],
            ["Service", c.psc && `${tidyName(c.psc_label)} (${c.psc})`],
            ["Last edited", formatDate(c.last_modified)],
          ]}
        />
      </section>
    </article>
  );
}
