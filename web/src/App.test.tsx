// @vitest-environment jsdom
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";
import { App } from "./App";
import { type Sent, server, show } from "./test/render";

let status: { has_data: boolean; sources: unknown[] };
let sent: Sent[];
const source = (key: string, finished: string) => ({
  key, label: key, progress: null,
  last_run: { status: "done", message: "", finished, last_success: finished, added: 1, changed: 0, removed: 0, total: 1 },
});
const list = { total: 0, page: 1, page_size: 50, everything: null, items: [] };
const count = (path: string) => sent.filter((r) => r.path === path).length;

beforeEach(() => {
  const now = new Date().toISOString();
  status = { has_data: true, sources: [source("sam", now), source("contracts", now)] };
  sent = server({
    "GET /api/status": () => status,
    "GET /api/profile": () => null,
    "GET /api/notices": () => list,
    "GET /api/facets/notices": () => ({ agencies: [], states: [], set_asides: [] }),
    "POST /api/sync/sam": () => ({ started: true }),
    "POST /api/sync/contracts": () => ({ started: true }),
  });
});

test("an empty database asks to download first", async () => {
  status.has_data = false;
  show(<App />);
  expect(await screen.findByRole("button", { name: "Download the data" })).toBeTruthy();
});

test("a filter that finds nothing is not an empty database", async () => {
  history.replaceState(null, "", "/opportunities?stage=award");
  show(<App />);
  expect(await screen.findByRole("heading", { name: "Opportunities" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Download the data" })).toBeNull();
});

test("Update data updates every source, and the lists load again after it", async () => {
  history.replaceState(null, "", "/opportunities");
  const { client } = show(<App />);
  await waitFor(() => expect(count("/api/notices")).toBe(1));
  const top = within(screen.getByRole("banner"));
  await userEvent.click(await top.findByRole("button", { name: /^Updated/ }));
  await userEvent.click(await top.findByRole("button", { name: "Update data" }));
  await waitFor(() => expect(count("/api/sync/sam") + count("/api/sync/contracts")).toBe(2));
  status = { ...status, sources: [source("sam", "2030-01-01T00:00:00Z"), status.sources[1]] };
  await act(() => client.invalidateQueries({ queryKey: ["status"] }));
  await waitFor(() => expect(count("/api/notices")).toBe(2));
});

const profile = { name: "Harbor", summary: "", keywords: ["roof"], naics: [], statuses: [], states: [], exclude: [],
  min_value: null, max_value: null, updated: "v1" };

test("the first screen lists what closes next", async () => {
  const closing = { id: "n1", title: "Roof repair", deadline: "", deadline_utc: "", agency: "Agency", level: 3 };
  server({
    "GET /api/status": () => status,
    "GET /api/profile": () => profile,
    "GET /api/industries": () => ({}),
    "GET /api/overview": () => ({
      open: 1, open_strong: 1, open_new: 0, due_soon: 1, early: 0, recompetes: { count: 0, amount: 0 },
      closing: [closing], best: [], months: [], agencies: [],
    }),
  });
  show(<App />);
  expect(await screen.findByRole("link", { name: /Roof repair/i })).toBeTruthy();
});

test("a screen that didn't load gives the reason", async () => {
  server({
    "GET /api/status": () => status,
    "GET /api/profile": () => profile,
    "GET /api/overview": () => Response.json({ detail: "The disk is full." }, { status: 500 }),
  });
  show(<App />);
  expect(await screen.findByText("The disk is full.")).toBeTruthy();
});
