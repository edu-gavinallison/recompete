import { daysUntil, localDate } from "../lib/format";

/** Tear-off date on each row. Its paper color shows how close the date is. */
export function Stub(props: { date: string; soon: number; near: number }) {
  if (!props.date) {
    return (
      <span className="stub none">
        <span className="month">No date</span>
      </span>
    );
  }
  const days = daysUntil(props.date);
  const date = localDate(props.date);
  const tone = days < 0 ? "past" : days <= props.soon ? "soon" : days <= props.near ? "near" : "";
  const thisYear = date.getFullYear() === new Date().getFullYear();
  return (
    <span className={`stub ${tone}`} aria-hidden="true">
      <span className="month">{date.toLocaleDateString("en-US", { month: "short" })}</span>
      <span className="day">{date.getDate()}</span>
      {!thisYear && <span className="year">{date.getFullYear()}</span>}
    </span>
  );
}
