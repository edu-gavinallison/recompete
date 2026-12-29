// @vitest-environment jsdom
import { QueryClient } from "@tanstack/react-query";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";
import type { ContractRow, NoticeRow } from "../lib/api";
import { EMPTY } from "../lib/profile";
import { type Sent, server, show } from "../test/render";
import { Contracts } from "./Contracts";
import { Notices } from "./Notices";

const HOUR = 3_600_000;
const inHours = (n: number) => new Date(Date.now() + n * HOUR).toISOString().replace(/\.\d+Z$/, "Z");
const notice = (id: string, hours: number): NoticeRow => ({
  id, title: `Notice ${id}`, kind: "open", type_label: "Solicitation", url: "", posted: "2026-12-01 09:00:00",
  deadline: inHours(hours), deadline_utc: inHours(hours), solicitation: "", agency: "Agency", subagency: "",
  set_aside: "", naics: "", state: "", city: "", excerpt: "", level: 3,
  reasons: { title: ["help desk"], text: [], industry: "" },
} as unknown as NoticeRow);
const contract = (id: string, award_type: string): ContractRow => ({
  id, excerpt: `Contract ${id}`, incumbent: "Acme", agency: "Agency", subagency: "", amount: 1000, state: "OH",
  award_type, end_date: "2030-03-31", psc_label: "", level: null, reasons: null, replacement_out: 0,
} as unknown as ContractRow);

let profile: unknown;
let pages: number;
let sent: Sent[];
let grades: object;
beforeEach(() => {
  profile = { ...EMPTY, keywords: ["help desk"], updated: "v1" };
  pages = 1;
  grades = { claude: true, running: false, problem: "", waiting: 17000, graded: 0, cents: 17.4 };
  const page = (items: unknown[]) => ({ total: pages > 1 ? pages * 50 : items.length, page: 1, page_size: 50, everything: null, items });
  sent = server({
    "GET /api/profile": () => profile,
    "GET /api/notices": () => page([notice("near", 5.5), notice("next", 6 * 24), notice("far", 40 * 24)]),
    "GET /api/contracts": () => page([
      { ...contract("order", "DELIVERY ORDER"), replacement_out: 1 },
      contract("own", "DEFINITIVE CONTRACT"),
    ]),
    "GET /api/contracts/order": () => ({
      ...contract("order", "DELIVERY ORDER"),
      description: "Contract order", start_date: "2026-01-01", funding_agency: "", last_modified: "2026-01-01",
      notices: [{
        id: "near", title: "Elevator upkeep", kind: "open", type_label: "Solicitation", posted: "2026-12-01",
        deadline: "", deadline_utc: "", link: "likely",
        reasons: { words: ["elevator"], holder: false, office: true, place: "" },
      }],
    }),
    "GET /api/grading": () => grades,
    "POST /api/grading": () => (grades = { ...grades, running: true }),
    "GET /api/facets/notices": () => ({ agencies: [{ value: "Agency", count: 3 }], states: [], set_asides: [] }),
    "GET /api/facets/contracts": () => ({ agencies: [], states: [] }),
    "GET /api/contracts/timeline": () => [
      { month: "2030-02", count: 2, amount: 10 },
      { month: "2030-03", count: 1, amount: 5 },
    ],
  });
});
const last = (path: string) => Object.fromEntries(sent.filter((r) => r.path === path).at(-1)?.params ?? []);

test("the list asks for what fits, and for everything when told to", async () => {
  // The app knows the company before it shows a list.
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 60_000 } } });
  client.setQueryData(["profile"], profile);
  show(<Notices />, client);
  await waitFor(() => expect(last("/api/notices")).toEqual({ fit: "2", sort: "fit" }));
  await userEvent.click(await screen.findByRole("button", { name: "Include possible" }));
  await waitFor(() => expect(last("/api/notices").fit).toBe("1"));
  await userEvent.click(screen.getByRole("button", { name: "Everything" }));
  await waitFor(() => expect(last("/api/notices")).toEqual({ sort: "deadline" }));
});

test("without a company there is nothing to fit", async () => {
  profile = null;
  show(<Notices />);
  await waitFor(() => expect(last("/api/notices")).toEqual({ sort: "deadline" }));
});

test("only close deadlines are colored", async () => {
  show(<Notices />);
  const tone = (label: string) => screen.getAllByText(label)[0].closest(".when")?.className.trim();
  await screen.findAllByText(/hours left/);
  expect(tone("5 hours left")).toBe("when soon");
  expect(tone("6 days left")).toBe("when near");
  expect(tone("40 days left")).toBe("when");
});

test("pressing a month lists the contracts that end in it", async () => {
  show(<Contracts />);
  await userEvent.click(await screen.findByRole("button", { name: /^February 2030/ }));
  await waitFor(() => expect(last("/api/contracts")).toMatchObject({ ends_from: "2030-02-01", ends_to: "2030-02-28" }));
  await userEvent.click(screen.getByRole("button", { name: "Show all months" }));
  expect(screen.queryByRole("button", { name: "Show all months" })).toBeNull();
  expect(location.search).toBe("");
});

test("an order is told apart from a contract of its own", async () => {
  show(<Contracts />);
  await screen.findAllByText("Contract order");
  const labels = new Set(screen.getAllByText("Order under a larger contract").map((l) => l.closest("a, tr, li, button")?.textContent));
  expect(labels.size).toBeGreaterThan(0);
  for (const row of labels) expect(row).not.toContain("Contract own");
});

test("the filter menus are asked for the stage and fit on screen", async () => {
  history.replaceState(null, "", "/opportunities?stage=award&agency=Gone");
  show(<Notices />);
  await waitFor(() => expect(last("/api/facets/notices")).toEqual({ stage: "award", fit: "2" }));
  // A choice this stage has none of can still be cleared.
  await userEvent.click(screen.getByRole("button", { name: /Gone/ }));
  await userEvent.click(await screen.findByRole("checkbox", { name: /Gone/ }));
  await waitFor(() => expect(location.search).toBe("?stage=award"));
});

test("typing in the search box searches", async () => {
  show(<Notices />);
  await userEvent.type(screen.getByRole("searchbox", { name: /Search/ }), "roof");
  await waitFor(() => expect(last("/api/notices").q).toBe("roof"));
});

test("a value range is sent as its lowest or highest amount", async () => {
  show(<Contracts />);
  const value = await screen.findByRole("combobox", { name: "Value" });
  await userEvent.selectOptions(value, "$5M and up");
  await waitFor(() => expect(last("/api/contracts").min_amount).toBe("5000000"));
  await userEvent.selectOptions(value, "Under $250K");
  await waitFor(() => expect(last("/api/contracts").max_amount).toBe("250000"));
  expect(last("/api/contracts").min_amount).toBeUndefined();
});

test("Next goes one page further", async () => {
  pages = 3;
  show(<Notices />);
  await userEvent.click(await screen.findByRole("button", { name: "Next" }));
  await waitFor(() => expect(last("/api/notices").page).toBe("2"));
  expect(await screen.findByText("Page 2 of 3")).toBeTruthy();
});

test("a contract opens with its notices and a warning about larger agreements", async () => {
  show(<Contracts />);
  await screen.findAllByText("Contract order");
  // Only the one with a replacement says so.
  expect(screen.getAllByText("Possible replacement is out")).toHaveLength(1);
  await userEvent.click(screen.getByRole("link", { name: /Contract order/ }));
  expect(await screen.findByRole("heading", { name: "Possible replacement" })).toBeTruthy();
  const details = screen.getByRole("region", { name: "Details" });
  expect(details.textContent).toContain("Elevator upkeep");
  expect(details.querySelector(".note")?.textContent).toMatch(/larger/);
});

test("grading says what it costs, and starts only on a click", async () => {
  profile = { ...EMPTY, summary: "We fix desks.", keywords: ["help desk"], updated: "v1" };
  show(<Contracts />);
  await userEvent.click(await screen.findByRole("button", { name: "Grade with AI" }));
  const panel = screen.getByRole("group", { name: "AI grades" });
  expect(panel.textContent).toContain("about 17 cents");
  expect(sent.some((r) => r.method === "POST")).toBe(false);
  await userEvent.click(screen.getByRole("button", { name: "Grade 17,000 contracts" }));
  expect(await screen.findByText(/Claude is grading contracts/)).toBeTruthy();
  expect(sent.filter((r) => r.method === "POST")).toHaveLength(1);
});
