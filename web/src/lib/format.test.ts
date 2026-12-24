import { expect, test } from "vitest";
import {
  calm,
  daysUntil, dueLabel, endLabel, formatDeadline, monthEnd, parseMoney, tidyName, tidyTitle,
} from "./format";

const today = new Date(2026, 11, 24, 23, 30);

test("days are counted by calendar date", () => {
  expect(daysUntil("2026-12-24T01:00:00Z", today)).toBe(0);
  expect(daysUntil("2026-12-25", today)).toBe(1);
  expect(daysUntil("2027-03-24", today)).toBe(90);
});

test("labels read naturally", () => {
  expect(dueLabel(1)).toBe("Due tomorrow");
  expect(dueLabel(12)).toBe("12 days left");
  expect(endLabel(-1)).toBe("Ended 1 day ago");
  expect(endLabel(90)).toBe("Ends in 3 months");
});

test("deadlines keep the agency's own clock", () => {
  expect(formatDeadline("2027-01-04T09:00:00-05:00")).toBe("Jan 4, 2027, 9:00 am (UTC-05)");
  expect(formatDeadline("2027-01-04T00:30:00Z")).toBe("Jan 4, 2027, 12:30 am (UTC)");
  expect(formatDeadline("2026-11-30")).toBe("Nov 30, 2026");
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

test("contract sizes are read the way people write them", () => {
  expect(parseMoney("1.5M")).toBe(1_500_000);
  expect(parseMoney("250k")).toBe(250_000);
  expect(parseMoney("$25,000.50")).toBe(25_001);
  expect(parseMoney("$1 million")).toBe(1_000_000);
  expect(parseMoney("  ")).toBeNull();
  for (const unclear of ["-500", "lots", "1.2.3", "5 apples"]) expect(parseMoney(unclear)).toBeUndefined();
});
