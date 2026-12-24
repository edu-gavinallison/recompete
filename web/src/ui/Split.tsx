import { type MouseEvent, type ReactNode, useEffect, useRef } from "react";
import { number } from "../lib/format";
import { navigate, useUrl } from "../lib/url";

interface Item {
  id: string;
}

/** A list with the selected item open beside it, or on top of it on a phone. */
export function Split<T extends Item>(props: {
  items: T[] | undefined;
  total: number;
  pageSize: number;
  loading: boolean;
  error: Error | null;
  onRetry: () => void;
  noun: [one: string, many: string];
  sort: ReactNode;
  empty: ReactNode;
  row: (item: T) => ReactNode;
  detail: (id: string) => ReactNode;
}) {
  const { path, params, update } = useUrl();
  const selected = params.get("id");
  const page = Number(params.get("page")) || 1;
  const pages = Math.max(1, Math.ceil(props.total / props.pageSize));
  const list = useRef<HTMLDivElement>(null);
  const pane = useRef<HTMLElement>(null);
  const { items } = props;

  const href = (id: string) => {
    const next = new URLSearchParams(params);
    next.set("id", id);
    return `${path}?${next}`;
  };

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
      list.current?.querySelector(`[data-id="${CSS.escape(next.id)}"]`)?.scrollIntoView({ block: "nearest" });
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [items, selected, update]);

  useEffect(() => {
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
    <div className={selected ? "split open" : "split"}>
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
                  className="row"
                  href={href(item.id)}
                  data-id={item.id}
                  aria-current={item.id === selected || undefined}
                  onClick={(e) => open(e, item.id)}
                >
                  {props.row(item)}
                </a>
              </li>
            ))}
            {!items &&
              Array.from({ length: 8 }, (_, i) => (
                <li key={i} className="row ghost" aria-hidden="true">
                  <span className="stub" />
                  <span />
                </li>
              ))}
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
      <section className="detail" ref={pane} aria-label="Details">
        {selected ? (
          <>
            <div className="closebar">
              <button type="button" className="button" onClick={() => update({ id: null })}>
                Close
              </button>
            </div>
            {props.detail(selected)}
          </>
        ) : (
          <div className="message">
            <p>Choose one from the list to read it here.</p>
            <p className="quiet">
              <kbd>j</kbd> and <kbd>k</kbd> move through the list. <kbd>/</kbd> jumps to search.
            </p>
          </div>
        )}
      </section>
    </div>
  );
}

export function Facts(props: { items: [label: string, value: ReactNode][] }) {
  return (
    <dl className="facts">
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
