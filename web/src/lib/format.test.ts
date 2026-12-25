import { expect, test } from "vitest";
import {
  calm,
  daysUntil, due, endLabel, formatDeadline, monthEnd, parseMoney, renewalSignal, tidyName, tidyTitle, underLarger,
} from "./format";

const today = new Date(2026, 11, 24, 23, 30);

test("days are counted by calendar date", () => {
  expect(daysUntil("2026-12-24T01:00:00Z", today)).toBe(0);
  expect(daysUntil("2026-12-25", today)).toBe(1);
  expect(daysUntil("2027-03-24", today)).toBe(90);
});

test("labels read naturally", () => {
  expect(endLabel(-1)).toBe("Ended 1 day ago");
  expect(endLabel(90)).toBe("Ends in 3 months");
});

test("the last day before a deadline counts in hours", () => {
  // Times without a zone are read in the zone of the computer running the test, like the app does.
  const at = (text: string) => new Date(text);
  const label = (local: string, now = at("2026-12-24T17:00:00")) => {
    const utc = at(local).toISOString();
    return due(utc, utc, now);
  };
  expect(label("2026-12-25T00:00:00")).toEqual({ label: "7 hours left", tone: "soon" }); // tonight, not tomorrow
  expect(label("2026-12-24T17:20:00").label).toBe("20 minutes left");
  expect(label("2026-12-24T16:59:00")).toEqual({ label: "Closed", tone: "" });
  expect(label("2026-12-27T12:00:00").tone).toBe("soon");
  expect(label("2026-12-28T12:00:00").tone).toBe("near");
  expect(label("2026-12-25T18:00:00").label).toBe("Due tomorrow");
  expect(label("2026-12-26T00:00:00").label).toBe("Due tomorrow");
  expect(label("2027-01-02T12:00:00")).toEqual({ label: "9 days left", tone: "near" });
  expect(label("2027-01-05T12:00:00")).toEqual({ label: "12 days left", tone: "" });
});

test("a deadline without a time counts in days, until the day is over everywhere", () => {
  const closes = new Date(2026, 11, 25, 4, 59, 59).toISOString();
  const label = (...now: [number, number, number, number]) => due("2026-12-24", closes, new Date(...now)).label;
  expect(label(2026, 11, 23, 9)).toBe("Due tomorrow");
  expect(label(2026, 11, 24, 20)).toBe("Due today");
  expect(label(2026, 11, 25, 1)).toBe("Closing now");
  expect(label(2026, 11, 25, 9)).toBe("Closed");
  expect(due("soon", "").label).toBe("Check the date");
});

test("deadlines keep the agency's own clock", () => {
  expect(formatDeadline("2027-01-04T09:00:00-05:00")).toBe("Jan 4, 2027, 9:00 am (UTC-05)");
  expect(formatDeadline("2027-01-04T00:30:00Z")).toBe("Jan 4, 2027, 12:30 am (UTC)");
  expect(formatDeadline("2026-11-30")).toBe("Nov 30, 2026, no time given");
  expect(formatDeadline("2027-01-04T16:00:00")).toBe("Jan 4, 2027, 4:00 pm (no time zone given)");
  expect(formatDeadline("2026-12-25T00:00:00-05:00")).toBe("Dec 25, 2026, 12:00 am (UTC-05), as that day begins");
  expect(formatDeadline("")).toBe("");
});

test("agency names are readable", () => {
  expect(tidyName("HOMELAND SECURITY, DEPARTMENT OF")).toBe("Department of Homeland Security");
  expect(tidyName("INTERIOR, DEPARTMENT OF THE")).toBe("Department of the Interior");
  expect(tidyName("DEPT OF DEFENSE")).toBe("Department of Defense");
  expect(tidyName("LOGC2 INC")).toBe("LOGC2 Inc");
  expect(tidyName("DLA DISTRIBUTION")).toBe("DLA Distribution");
  expect(tidyName("Public Buildings Service")).toBe("Public Buildings Service");
});

test("titles lose their code prefix, never everything", () => {
  expect(tidyTitle("Z1--Elevator repair")).toBe("Elevator repair");
  expect(tidyTitle("Z1--")).toBe("Z1--");
});

test("month ends account for leap years", () => {
  expect(monthEnd("2028-02")).toBe("2028-02-29");
});

test("contract descriptions lose their capitals but keep abbreviations", () => {
  expect(calm("HELP DESK FOR THE IT OFFICE. NASA HQ")).toBe("Help desk for the IT office. NASA HQ");
  expect(calm("PROGRAM SUPPORT (ITCPSS)")).toBe("Program support (ITCPSS)");
  expect(calm("Already mixed Case")).toBe("Already mixed Case");
});

test("agency acronyms and company endings survive tidying", () => {
  expect(tidyName("NATIONAL GEOSPATIAL-INTELLIGENCE AGENCY (NGA)")).toBe(
    "National Geospatial-Intelligence Agency (NGA)",
  );
  expect(tidyName("ACME SYSTEMS, LLC.")).toBe("Acme Systems, LLC");
});

test("orders under a larger contract are called that", () => {
  expect(underLarger("DELIVERY ORDER")?.label).toBe("Order under a larger contract");
  expect(underLarger("BPA CALL")?.label).toBe("Call under a purchase agreement");
  expect(underLarger("DEFINITIVE CONTRACT")).toBeNull();
  expect(underLarger("PURCHASE ORDER")).toBeNull(); // a small contract of its own
});

test("contract sizes are read the way people write them", () => {
  expect(parseMoney("1.5M")).toBe(1_500_000);
  expect(parseMoney("250k")).toBe(250_000);
  expect(parseMoney("$25,000.50")).toBe(25_001);
  expect(parseMoney("$1 million")).toBe(1_000_000);
  expect(parseMoney("  ")).toBeNull();
  for (const unclear of ["-500", "lots", "1.2.3", "5 apples"]) expect(parseMoney(unclear)).toBeUndefined();
});

test("late Defense data is never read as a contract that wasn't extended", () => {
  const defense = "Department of Defense";
  const other = "Department of the Interior";
  expect(renewalSignal("2020-06-30", "2020-05-01", other)).toMatch(/^No edits since it ended/);
  expect(renewalSignal("2020-06-30", "2020-05-01", defense)).toMatch(/90 days late, so an extension may not show/);
  for (const agency of [defense, other])
    expect(renewalSignal("2020-06-30", "2020-07-02", agency)).toMatch(/may have been extended/);
  expect(renewalSignal("2999-06-30", "2020-05-01", other)).toBeNull();
  expect(renewalSignal("2999-06-30", "2020-05-01", defense)).toMatch(/90 days late/);
});
