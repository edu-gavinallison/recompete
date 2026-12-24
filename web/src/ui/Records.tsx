import { type MouseEvent, type ReactNode, useEffect, useLayoutEffect, useRef, useSyncExternalStore } from "react";
import { number } from "../lib/format";
import { navigate, useUrl } from "../lib/url";

const phone = window.matchMedia("(max-width: 860px)");
const useNarrow = () =>
  useSyncExternalStore(
    (changed) => {
      phone.addEventListener("change", changed);
      return () => phone.removeEventListener("change", changed);
    },
    () => phone.matches,
  );

const useWidth = () =>
  useSyncExternalStore(
    (changed) => {
      window.addEventListener("resize", changed);
      return () => window.removeEventListener("resize", changed);
    },
    () => Math.floor(window.innerWidth / 20) * 20,
  );

export interface Column<T> {
  label: string;
  width: string; // a CSS grid track
  end?: boolean; // numbers and dates line up on the right
  from?: number; // left out of windows narrower than this, so titles keep their room
  cell: (item: T) => ReactNode;
}

/**
 * A full-width table. Opening a record narrows it to a list and gives the room
 * to the record. On a phone it is always a list, and the record covers it.
 */
export function Records<T extends { id: string }>(props: {
  items: T[] | undefined;
  total: number;
  pageSize: number;
  loading: boolean;
  error: Error | null;
  onRetry: () => void;
  noun: [one: string, many: string];
  sort: ReactNode;
  empty: ReactNode;
  hidden?: ReactNode;
  columns: Column<T>[];
  compact: (item: T) => ReactNode;
  detail: (id: string) => ReactNode;
}) {
  const { path, params, update } = useUrl();
  const selected = params.get("id");
  const list = useRef<HTMLDivElement>(null);
  const pane = useRef<HTMLElement>(null);
  const narrow = useNarrow() || Boolean(selected);
  const page = Number(params.get("page")) || 1;
  const pages = Math.max(1, Math.ceil(props.total / props.pageSize));
  const { items } = props;
  const width = useWidth();
  const columns = props.columns.filter((c) => width >= (c.from ?? 0));
  const tracks = { gridTemplateColumns: columns.map((c) => c.width).join(" ") };

  const href = (id: string) => {
    const next = new URLSearchParams(params);
    next.set("id", id);
    return `${path}?${next}`;
  };
  const rowOf = (id: string) => list.current?.querySelector(`[data-id="${CSS.escape(id)}"]`);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "Escape" && selected) return update({ id: null });
      if (target.matches("input, select, textarea")) return;
      if (e.key === "/") {
        e.preventDefault();
        document.getElementById("search")?.focus();
      }
      const step = e.key === "j" ? 1 : e.key === "k" ? -1 : 0;
      if (!step || !items?.length) return;
      const at = items.findIndex((i) => i.id === selected);
      const next = items[at < 0 ? 0 : Math.min(items.length - 1, Math.max(0, at + step))];
      update({ id: next.id }, true);
      rowOf(next.id)?.scrollIntoView({ block: "nearest" });
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [items, selected, update]);

  // Rows change height when the table becomes a list, so find the place again.
  const last = useRef(selected);
  useLayoutEffect(() => {
    // Keep keyboard focus on the row that is open when moving with j and k.
    const row = selected ? rowOf(selected) : null;
    if (row && list.current?.contains(document.activeElement)) (row as HTMLElement).focus({ preventScroll: true });
    const opened = Boolean(selected) !== Boolean(last.current);
    const id = selected ?? last.current;
    if (opened && id) rowOf(id)?.scrollIntoView({ block: "center" });
    last.current = selected;
    pane.current?.scrollTo(0, 0);
  }, [selected]);

  const open = (e: MouseEvent, id: string) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
    e.preventDefault();
    navigate(href(id), Boolean(selected));
  };
  const turn = (to: number) => {
    update({ page: to > 1 ? String(to) : null, id: null });
    list.current?.scrollTo(0, 0);
  };

  return (
    <div className={selected ? "records open" : "records"}>
      <div className="list" ref={list}>
        <div className="listhead">
          <p role="status">
            {items ? (
              <>
                <strong>{number(props.total)}</strong> {props.noun[props.total === 1 ? 0 : 1]}
              </>
            ) : (
              "Loading"
            )}
          </p>
          {props.sort}
        </div>
        {!props.error && props.hidden}
        {!narrow && Boolean(items?.length) && (
          <div className="cells heads" style={tracks} aria-hidden="true">
            {columns.map((c) => (
              <span key={c.label} className={c.end ? "end" : undefined}>
                {c.label}
              </span>
            ))}
          </div>
        )}
        {props.error ? (
          <div className="message" role="alert">
            <h2>This list didn’t load</h2>
            <p>{props.error.message}</p>
            <button type="button" className="button" onClick={props.onRetry}>
              Try again
            </button>
          </div>
        ) : items?.length === 0 ? (
          props.empty
        ) : (
          <ul className={props.loading ? "rows stale" : "rows"}>
            {items?.map((item) => (
              <li key={item.id}>
                <a
                  className={narrow ? "row compact" : "row cells"}
                  style={narrow ? undefined : tracks}
                  href={href(item.id)}
                  data-id={item.id}
                  aria-current={item.id === selected || undefined}
                  onClick={(e) => open(e, item.id)}
                >
                  {narrow
                    ? props.compact(item)
                    : columns.map((c) => (
                        <span key={c.label} className={c.end ? "end" : undefined}>
                          {c.cell(item)}
                        </span>
                      ))}
                </a>
              </li>
            ))}
            {!items && Array.from({ length: 10 }, (_, i) => <li key={i} className="row ghost" aria-hidden="true" />)}
          </ul>
        )}
        {pages > 1 && !props.error && (
          <nav className="pages" aria-label="Pages">
            <button type="button" className="button" disabled={page <= 1} onClick={() => turn(page - 1)}>
              Previous
            </button>
            <span>
              Page {number(page)} of {number(pages)}
            </span>
            <button type="button" className="button" disabled={page >= pages} onClick={() => turn(page + 1)}>
              Next
            </button>
          </nav>
        )}
      </div>
      {selected && (
        <section className="detail" ref={pane} aria-label="Details">
          <div className="closebar">
            <button type="button" className="button" onClick={() => update({ id: null })}>
              Close
            </button>
          </div>
          {props.detail(selected)}
        </section>
      )}
    </div>
  );
}

export function Facts(props: { items: [label: string, value: ReactNode][]; className?: string }) {
  return (
    <dl className={props.className ?? "facts"}>
      {props.items
        .filter(([, value]) => value)
        .map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
    </dl>
  );
}

/** A date and how far off it is. Only close dates get a color. */
export function When(props: { date: string; note: string; tone?: "" | "near" | "soon" }) {
  return (
    <span className={`when ${props.tone ?? ""}`}>
      <span>{props.date}</span>
      <small>{props.note}</small>
    </span>
  );
}

export function LoadProblem(props: { what: string; error: Error; onRetry: () => void }) {
  return (
    <div className="message" role="alert">
      <h2>{props.what} didn’t load</h2>
      <p>{props.error.message}</p>
      <button type="button" className="button" onClick={props.onRetry}>
        Try again
      </button>
    </div>
  );
}
