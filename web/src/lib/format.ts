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

/** Days up to two months out, months up to two years, then years. */
export function span(days: number): string {
  const n = Math.abs(days);
  if (n < 60) return count(n, "day");
  return n < 730 ? count(Math.round(n / 30.4), "month") : count(Math.floor(n / 365), "year");
}

export interface Due {
  label: string;
  tone: "" | "near" | "soon";
}

/**
 * How long is left. `utc` is the moment it closes.
 *
 * A date alone doesn't say when, and "Dec 25, 12:00 am" is over before that day starts, so the
 * last day counts in hours when the agency gave a time.
 */
export function due(deadline: string, utc: string, now = new Date()): Due {
  if (!utc) return { label: "Check the date", tone: "" };
  const left = new Date(utc).getTime() - now.getTime();
  if (left <= 0) return { label: "Closed", tone: "" };
  const exact = /T.*(Z|[+-]\d\d:\d\d)$/.test(deadline);
  if (exact && left < DAY) {
    const minutes = Math.ceil(left / 60_000);
    return { label: `${minutes < 60 ? count(minutes, "minute") : count(Math.floor(minutes / 60), "hour")} left`, tone: "soon" };
  }
  const last = new Date(new Date(utc).getTime() - 1);
  const day = [last.getFullYear(), last.getMonth() + 1, last.getDate()].map((n) => String(n).padStart(2, "0")).join("-");
  const days = daysUntil(exact ? day : deadline, now);
  const tone = days <= 3 ? "soon" : days <= 10 ? "near" : "";
  if (days < 0) return { label: "Closing now", tone }; // still the same day further west
  if (days < 2) return { label: days ? "Due tomorrow" : "Due today", tone };
  return { label: `${span(days)} left`, tone };
}

export function endLabel(days: number): string {
  if (days < 0) return `Ended ${span(days)} ago`;
  if (days === 0) return "Ends today";
  return `Ends in ${span(days)}`;
}

/** "Jan 9", with the year only when it isn't this one. */
export function shortDate(value: string, today = new Date()): string {
  if (!value) return "";
  const date = localDate(value);
  return date.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    ...(date.getFullYear() !== today.getFullYear() && { year: "numeric" }),
  });
}

const dateFormat = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
});

export const formatDate = (value: string) => (value ? dateFormat.format(localDate(value)) : "");

/** The deadline as the agency wrote it, including its own time zone or that it left one out. */
export function formatDeadline(value: string): string {
  const time = value.match(/T(\d{2}):(\d{2}).*?(Z|[+-]\d{2}:\d{2})?$/);
  if (!time) return value && `${formatDate(value)}, no time given`;
  const hour = Number(time[1]);
  const clock = `${hour % 12 || 12}:${time[2]} ${hour < 12 ? "am" : "pm"}`;
  const zone = time[3] ? `UTC${time[3] === "Z" ? "" : time[3].replace(":00", "")}` : "no time zone given";
  const midnight = hour === 0 && time[2] === "00" ? ", as that day begins" : "";
  return `${formatDate(value)}, ${clock} (${zone})${midnight}`;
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

/** Reads "1.5M", "250k" or "$25,000". Blank is null, and anything unclear is undefined. */
export function parseMoney(text: string): number | null | undefined {
  const plain = text.toLowerCase().replace(/[$,\s]/g, "");
  if (!plain) return null;
  const parts = plain.match(/^(\d+\.?\d*|\.\d+)(k|thousand|m|mm|million|b|billion)?$/);
  if (!parts) return undefined;
  const scale = { k: 1e3, t: 1e3, m: 1e6, b: 1e9 }[parts[2]?.[0] ?? ""] ?? 1;
  const value = Math.round(Number(parts[1]) * scale);
  return value < 1e13 ? value : undefined;
}

export const number = (value: number) => value.toLocaleString("en-US");

const SMALL = new Set(["of", "the", "and", "for", "in", "on", "to", "at", "by"]);
const ABBREVIATIONS = new Set([
  "US", "USA", "U.S.", "DLA", "NASA", "GSA", "VA", "FEMA", "NAVSUP", "NAVFAC", "NAVSEA", "NAVAIR",
  "FBI", "TSA", "FAA", "NIH", "CDC", "IRS", "LLC", "LLP", "LP", "BPA", "II", "III", "IV", "JV", "IT",
  "PBS", "FAS", "AFB", "BLM", "JSSC", "ITOSS", "USCG", "USDA", "NOAA", "NGA", "USAID", "DHS", "HHS", "DOD", "SAIC", "IBM", "KBR", "CACI",
]);

/** Agencies publish names in capitals: "HOMELAND SECURITY, DEPARTMENT OF". */
export function tidyName(name: string): string {
  if (!name || name !== name.toUpperCase()) return name;
  const flipped = name.replace(/^(.+), ((?:DEPARTMENT|AGENCY|OFFICE|BUREAU) (?:OF|FOR)(?: THE)?)$/, "$2 $1");
  return flipped
    .replace(/^DEPT\b/, "DEPARTMENT")
    .split(/(\s+|[/(),-])/)
    .map((word, i, parts) => {
      if (word === "LLC." || word === "INC.") return word === "LLC." ? "LLC" : "Inc.";
      if (parts[i - 1] === "(" && parts[i + 1] === ")") return word; // "(NGA)" is always an acronym
      if (ABBREVIATIONS.has(word) || /\d/.test(word)) return word;
      const lower = word.toLowerCase();
      if (i > 0 && SMALL.has(lower)) return lower;
      return lower.charAt(0).toUpperCase() + lower.slice(1);
    })
    .join("");
}

/** Contract descriptions are published in capitals. Sentence case is easier to read. */
export function calm(text: string): string {
  if (!text || text !== text.toUpperCase()) return text;
  let start = true;
  return text.replace(/[A-Z0-9][A-Z0-9.&'’]*/g, (word, at: number) => {
    const bare = word.replace(/\W+$/, "");
    const bracketed = text[at - 1] === "(" && text[at + word.length] === ")" && bare.length < 9;
    const keep = bracketed || ABBREVIATIONS.has(bare) || /\d|&/.test(bare) || (bare.length > 1 && !/[AEIOUY]/.test(bare));
    const lower = word.toLowerCase();
    const shown = keep ? word : start ? lower.charAt(0).toUpperCase() + lower.slice(1) : lower;
    start = word.endsWith(".");
    return shown;
  });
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

/** Two thirds of the records are not contracts of their own, and often aren't advertised again. */
export function underLarger(awardType: string): { label: string; note: string } | null {
  if (awardType === "DELIVERY ORDER")
    return {
      label: "Order under a larger contract",
      note: "This is an order under a larger contract. The next one often goes to a company that already holds that contract, with no notice on SAM.gov.",
    };
  if (awardType === "BPA CALL")
    return {
      label: "Call under a purchase agreement",
      note: "This is a call under a purchase agreement. The next one often goes to a company that already holds the agreement, with no notice on SAM.gov.",
    };
  return null;
}

/** The Department of Defense publishes its contracts and their changes 90 days late. */
export const publishedLate = (agency: string) => agency === "Department of Defense";

/** What past-due and recently edited contracts usually mean. */
export function renewalSignal(endDate: string, lastModified: string, agency: string): string | null {
  if (daysUntil(endDate) >= 0)
    return publishedLate(agency)
      ? "Defense publishes changes 90 days late, so this end date may already be out of date"
      : null;
  if (lastModified >= endDate) return "Edited since it ended, so it may have been extended";
  return publishedLate(agency)
    ? "Defense publishes changes 90 days late, so an extension may not show yet"
    : "No edits since it ended, so check its status";
}
