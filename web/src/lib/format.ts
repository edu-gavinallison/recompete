const DAY = 86_400_000;

/** "2026-12-24" as a local date. Parsing it directly would give UTC midnight. */
export function localDate(value: string): Date {
  const [y, m, d] = value.slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function daysUntil(value: string, today = new Date()): number {
  const start = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  return Math.round((localDate(value).getTime() - start.getTime()) / DAY);
}

const count = (n: number, unit: string) => `${n} ${unit}${n === 1 ? "" : "s"}`;

/** Days up to two months out, then months. */
export function span(days: number): string {
  const n = Math.abs(days);
  return n < 60 ? count(n, "day") : count(Math.round(n / 30.4), "month");
}

export function dueLabel(days: number): string {
  if (days < 0) return "Closed";
  if (days === 0) return "Due today";
  if (days === 1) return "Due tomorrow";
  return `${span(days)} left`;
}

export function endLabel(days: number): string {
  if (days < 0) return `Ended ${span(days)} ago`;
  if (days === 0) return "Ends today";
  return `Ends in ${span(days)}`;
}

const dateFormat = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
});

export const formatDate = (value: string) => (value ? dateFormat.format(localDate(value)) : "");

/** The deadline exactly as the agency wrote it, including its own time zone. */
export function formatDeadline(value: string): string {
  const time = value.match(/T(\d{2}):(\d{2}).*?(Z|[+-]\d{2}:\d{2})$/);
  if (!time) return formatDate(value);
  const hour = Number(time[1]);
  const clock = `${hour % 12 || 12}:${time[2]} ${hour < 12 ? "am" : "pm"}`;
  return `${formatDate(value)}, ${clock} (UTC${time[3] === "Z" ? "" : time[3].replace(":00", "")})`;
}

export function ago(value: string, now = Date.now()): string {
  const minutes = Math.round((now - new Date(value).getTime()) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${count(minutes, "minute")} ago`;
  if (minutes < 60 * 36) return `${count(Math.round(minutes / 60), "hour")} ago`;
  return `${count(Math.round(minutes / 1440), "day")} ago`;
}

const moneyFormat = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  notation: "compact",
  maximumSignificantDigits: 3,
});

export const money = (value: number | null) =>
  value === null ? "Value not listed" : moneyFormat.format(value);

export const number = (value: number) => value.toLocaleString("en-US");

const SMALL = new Set(["of", "the", "and", "for", "in", "on", "to", "at", "by"]);
const ABBREVIATIONS = new Set([
  "US", "USA", "U.S.", "DLA", "NASA", "GSA", "VA", "FEMA", "NAVSUP", "NAVFAC", "NAVSEA", "NAVAIR",
  "FBI", "TSA", "FAA", "NIH", "CDC", "IRS", "LLC", "LLP", "LP", "BPA", "II", "III", "IV", "JV", "IT",
  "PBS", "FAS", "USAID", "DHS", "HHS", "DOD", "SAIC", "IBM", "KBR", "CACI",
]);

/** Agencies publish names in capitals: "HOMELAND SECURITY, DEPARTMENT OF". */
export function tidyName(name: string): string {
  if (!name || name !== name.toUpperCase()) return name;
  const flipped = name.replace(/^(.+), ((?:DEPARTMENT|AGENCY|OFFICE|BUREAU) (?:OF|FOR)(?: THE)?)$/, "$2 $1");
  return flipped
    .replace(/^DEPT\b/, "DEPARTMENT")
    .split(/(\s+|[/(),-])/)
    .map((word, i) => {
      if (ABBREVIATIONS.has(word) || /\d/.test(word)) return word;
      const lower = word.toLowerCase();
      if (i > 0 && SMALL.has(lower)) return lower;
      return lower.charAt(0).toUpperCase() + lower.slice(1);
    })
    .join("");
}

/** Many titles start with their product code: "Z1--Elevator repair". */
export const tidyTitle = (title: string) => title.replace(/^[A-Z0-9]{1,4}--/, "").trim() || title;

export function monthLabel(month: string, style: "short" | "long" = "short"): string {
  return localDate(`${month}-01`).toLocaleDateString("en-US", {
    month: style,
    ...(style === "long" && { year: "numeric" }),
  });
}

export function monthEnd(month: string): string {
  const [y, m] = month.split("-").map(Number);
  return `${month}-${new Date(y, m, 0).getDate()}`;
}

/** What past-due and recently edited contracts usually mean. */
export function renewalSignal(endDate: string, lastModified: string): string | null {
  if (daysUntil(endDate) >= 0) return null;
  return lastModified >= endDate
    ? "Edited since it ended, so it may have been extended"
    : "No edits since it ended, so check its status";
}
