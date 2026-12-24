import { number } from "../lib/format";
import { useUrl } from "../lib/url";

type Counted = { total: number; everything: number | null } | undefined;

function ShowAll({ label }: { label: string }) {
  const { update } = useUrl();
  return (
    <button type="button" className="link" onClick={() => update({ show: "all", page: null, id: null })}>
      {label}
    </button>
  );
}

/** Says when "Fits you" is hiding other matches for a search. */
export function Hidden({ found }: { found: Counted }) {
  const more = (found?.everything ?? 0) - (found?.total ?? 0);
  if (!found?.total || more <= 0) return null;
  return (
    <p className="hidden">
      {number(more)} more {more === 1 ? "matches" : "match"} your search outside this view.{" "}
      <ShowAll label="Search everything" />
    </p>
  );
}

/** An empty list, with advice that will actually find something. */
export function Nothing(props: { title: string; found: Counted; tip?: string; onClear: () => void }) {
  const { params } = useUrl();
  const elsewhere = props.found?.everything ?? 0;
  const filtered = [...params.keys()].some((k) => !["q", "show", "sort", "page", "id"].includes(k));
  return (
    <div className="message">
      <h2>{props.title}</h2>
      {elsewhere > 0 ? (
        <p>
          {number(elsewhere)} {elsewhere === 1 ? "record matches" : "records match"} outside this view, which only shows
          what fits your company. <ShowAll label={elsewhere === 1 ? "Show it" : "Show them"} />
        </p>
      ) : (
        <p>
          {params.get("q")
            ? `Try fewer or different words${filtered ? ", or remove a filter" : ""}.`
            : "Remove a filter to see more."}
          {props.tip && ` ${props.tip}`}
        </p>
      )}
      {(filtered || params.has("q")) && (
        <button type="button" className="button" onClick={props.onClear}>
          Clear search and filters
        </button>
      )}
    </div>
  );
}
