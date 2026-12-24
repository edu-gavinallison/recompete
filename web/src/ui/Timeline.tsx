import { useState } from "react";
import type { Month } from "../lib/api";
import { money, monthLabel, number } from "../lib/format";


/** Contracts ending each month. Pressing a month filters the list to it. */
export function Timeline(props: {
  months: Month[];
  selected: string | null;
  onSelect: (month: string | null) => void;
  height?: number;
}) {
  const height = props.height ?? 64;
  const [hover, setHover] = useState<string | null>(null);
  const now = new Date();
  const current = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
  const peak = Math.max(1, ...props.months.map((m) => m.count));
  const focus = props.months.find((m) => m.month === (hover ?? props.selected));
  const total = props.months.reduce((sum, m) => sum + m.count, 0);
  const value = props.months.reduce((sum, m) => sum + (m.amount ?? 0), 0);

  return (
    <section className="timeline" aria-label="Contracts ending by month">
      <p className="reading" aria-live="polite">
        {focus ? (
          <>
            <strong>{monthLabel(focus.month, "long")}</strong> {number(focus.count)}{" "}
            {focus.count === 1 ? "contract ends" : "contracts end"}, worth {money(focus.amount ?? 0)}
          </>
        ) : (
          <>
            <strong>All months</strong> {number(total)} {total === 1 ? "contract" : "contracts"}, worth {money(value)}
          </>
        )}
        {props.selected && (
          <button type="button" className="link" onClick={() => props.onSelect(null)}>
            Show all months
          </button>
        )}
      </p>
      <div className="bars" onPointerLeave={() => setHover(null)}>
        {props.months.map((m, i) => {
          const year = m.month.slice(0, 4);
          const newYear = i === 0 || props.months[i - 1].month.slice(0, 4) !== year;
          return (
            <button
              key={m.month}
              type="button"
              className={m.month < current ? "bar past" : "bar"}
              aria-pressed={m.month === props.selected}
              aria-label={`${monthLabel(m.month, "long")}: ${number(m.count)} ${m.count === 1 ? "contract" : "contracts"}, ${money(m.amount ?? 0)}`}
              onPointerEnter={() => setHover(m.month)}
              onFocus={() => setHover(m.month)}
              onBlur={() => setHover(null)}
              onClick={() => props.onSelect(m.month === props.selected ? null : m.month)}
            >
              <span className="track" style={{ height }}>
                <span className="fill" style={{ height: Math.max(3, (m.count / peak) * height) }} />
              </span>
              <span className="tick">{monthLabel(m.month)}</span>
              <span className="tick year">{m.month === current ? "Now" : newYear ? year : "\u00a0"}</span>
            </button>
          );
        })}
      </div>
    </section>
  );
}
