import type { Link, LinkedContract, LinkedNotice } from "../lib/api";
import { calm, daysUntil, dueLabel, endLabel, money, shortDate, tidyName, tidyTitle } from "../lib/format";
import { link } from "../lib/links";
import { When } from "./Records";

const list = (items: string[]) => new Intl.ListFormat("en", { type: "conjunction" }).format(items);

/** What the two records share, so the reader can judge a link that is only likely. */
function shared({ reasons: r }: Link, holder: string) {
  const same = [r.office ? "buying office" : "department", "type of work", r.place && `state (${r.place})`];
  return (
    <>
      Same {list(same.filter(Boolean))}. Both say <strong>{list(r.words)}</strong>
      {r.holder && `, and the notice mentions ${holder}`}.
    </>
  );
}

export function LinkedNotices({ notices, holder }: { notices: LinkedNotice[]; holder: string }) {
  if (!notices.length) return null;
  const certain = notices.every((n) => n.link === "named");
  return (
    <section className="links">
      <h2>{certain ? "Notices that name this contract" : "Possible replacement"}</h2>
      {!certain && <p className="quiet">Matched by rules, so read the notice before relying on it.</p>}
      <ul>
        {notices.map((n) => {
          const days = n.deadline ? daysUntil(n.deadline) : null;
          return (
            <li key={n.id}>
              <div>
                <a {...link(`/opportunities?id=${encodeURIComponent(n.id)}`)}>{tidyTitle(n.title)}</a>
                <p className="quiet">{n.type_label}</p>
                <p>{n.link === "named" ? "Gives this contract’s number." : shared(n, holder)}</p>
              </div>
              {days === null ? (
                <When date={shortDate(n.posted)} note="Posted" />
              ) : (
                <When date={shortDate(n.deadline)} note={dueLabel(days)} />
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export function LinkedContracts({ contracts }: { contracts: LinkedContract[] }) {
  if (!contracts.length) return null;
  const certain = contracts.every((c) => c.link === "named");
  const many = contracts.length > 1;
  return (
    <section className="links">
      <h2>
        {certain
          ? `${many ? "Contracts" : "Contract"} this notice names`
          : `${many ? "Contracts" : "Contract"} it may replace`}
      </h2>
      {!certain && <p className="quiet">Matched by rules, so check the contract before relying on it.</p>}
      <ul>
        {contracts.map((c) => {
          const holder = tidyName(c.incumbent) || "Company not listed";
          return (
            <li key={c.id}>
              <div>
                <a {...link(`/recompetes?id=${encodeURIComponent(c.id)}`)}>
                  {calm(c.description) || tidyName(c.psc_label) || "No description published"}
                </a>
                <p className="quiet">
                  Held by {holder}, {money(c.amount)}
                </p>
                <p>{c.link === "named" ? "The notice gives this contract’s number." : shared(c, holder)}</p>
              </div>
              <When date={shortDate(c.end_date)} note={endLabel(daysUntil(c.end_date))} />
            </li>
          );
        })}
      </ul>
    </section>
  );
}
