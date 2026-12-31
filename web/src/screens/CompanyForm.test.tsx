// @vitest-environment jsdom
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test } from "vitest";
import type { Profile, SavedProfile } from "../lib/api";
import { EMPTY } from "../lib/profile";
import { setUnsaved } from "../lib/unsaved";
import { type Sent, server, show } from "../test/render";
import { Company } from "./Company";

/** Behaves like the real one: a save has to name the version it replaces. */
let stored: SavedProfile;
let sent: Sent[];
let version = 1;
const store = (changes: Partial<Profile>) => (stored = { ...stored, ...changes, updated: `v${++version}` });

beforeEach(() => {
  stored = { ...EMPTY, name: "Harbor", keywords: ["help desk"], updated: "v1" };
  const levels = { strong: 1, good: 2, possible: 3 };
  sent = server({
    "GET /api/profile": () => stored,
    "GET /api/industries": () => ({ "238160": "Roofing Contractors" }),
    "POST /api/profile/preview": () => ({ notices: levels, contracts: levels, keywords: {}, suggested_naics: [] }),
    "PUT /api/profile": ({ body: { updated, ...profile } }) =>
      updated === stored.updated
        ? store(profile)
        : Response.json({ detail: "Your company was changed in another window." }, { status: 409 }),
  });
});
afterEach(() => setUnsaved(null));

const name = () => screen.findByLabelText<HTMLInputElement>("Company name");
const save = () => screen.getByRole<HTMLButtonElement>("button", { name: "Save and match" });
const saves = () => sent.filter((r) => r.method === "PUT").length;

async function open() {
  const shown = show(<Company />);
  // The app opens this screen only once the profile is known.
  await waitFor(() => expect(shown.client.getQueryData(["profile"])).toBeTruthy());
  shown.unmount();
  return { ...shown, ...show(<Company />, shown.client) };
}

test("saving sends the form once, and then there is nothing to save", async () => {
  await open();
  expect(save().disabled).toBe(true);
  await userEvent.type(await name(), " Tech");
  await userEvent.click(save());
  await screen.findByText(/^Saved\./);
  expect(stored.name).toBe("Harbor Tech");
  expect(save().disabled).toBe(true);
  await userEvent.type(await name(), "!");
  await userEvent.click(save());
  await waitFor(() => expect(stored.name).toBe("Harbor Tech!"));
  expect(saves()).toBe(2);
});

test("a company saved in another window isn't overwritten without asking", async () => {
  await open();
  await userEvent.type(await name(), " Tech");
  store({ keywords: ["roof repair"] });
  await userEvent.click(save());
  await screen.findByText(/changed in another window/);
  expect(stored).toMatchObject({ name: "Harbor", keywords: ["roof repair"] });

  await userEvent.click(await screen.findByRole("button", { name: "Show that version" }));
  expect((await name()).value).toBe("Harbor");
  expect(screen.getByText("roof repair")).toBeTruthy();
});

test("or yours can be kept", async () => {
  await open();
  await userEvent.type(await name(), " Tech");
  store({ keywords: ["roof repair"] });
  await userEvent.click(save());
  await userEvent.click(await screen.findByRole("button", { name: "keep mine" }));
  await userEvent.click(save());
  await waitFor(() => expect(stored).toMatchObject({ name: "Harbor Tech", keywords: ["help desk"] }));
});

test("a form without edits follows the saved company", async () => {
  const { client } = await open();
  store({ name: "Harbor Networks" });
  await client.invalidateQueries({ queryKey: ["profile"] });
  await waitFor(async () => expect((await name()).value).toBe("Harbor Networks"));
  expect(save().disabled).toBe(true);
});

test("closing the tab warns only while there are unsaved edits", async () => {
  const leaving = () => {
    const event = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(event);
    return event.defaultPrevented;
  };
  await open();
  expect(leaving()).toBe(false);
  await userEvent.type(await name(), " Tech");
  expect(leaving()).toBe(true);
  await userEvent.click(save());
  await screen.findByText(/^Saved\./);
  expect(leaving()).toBe(false);
});

test("changing the form drops the count for the version before", async () => {
  await open();
  const counts = () => sent.filter((r) => r.path === "/api/profile/preview");
  await waitFor(() => expect(counts().length).toBeGreaterThan(0));
  server({ "POST /api/profile/preview": () => new Promise(() => {}) }).push = (...asked) => sent.push(...asked);
  const before = counts().length;
  await userEvent.type(await name(), " Tech");
  await waitFor(() => expect(counts().length).toBe(before + 1));
  const waiting = counts().at(-1)!;
  expect(waiting.signal?.aborted).toBe(false);
  await userEvent.type(await name(), " Two");
  await waitFor(() => expect(waiting.signal?.aborted).toBe(true));
});

test("an industry found by name is added", async () => {
  await open();
  await userEvent.type(screen.getByLabelText("Find an industry by name or code"), "roof");
  await userEvent.click(await screen.findByRole("button", { name: /Roofing Contractors/ }));
  await userEvent.click(save());
  await waitFor(() => expect(stored.naics).toEqual(["238160"]));
});

test("a large business can't be ticked together with a small one", async () => {
  store({ statuses: ["small", "8a"] });
  await open();
  await userEvent.click(screen.getByRole("checkbox", { name: "Not a small business" }));
  await userEvent.click(save());
  await waitFor(() => expect(stored.statuses).toEqual(["large"]));
  await userEvent.click(screen.getByRole("checkbox", { name: /HUBZone/ }));
  await userEvent.click(save());
  await waitFor(() => expect(stored.statuses).toEqual(["hubzone"]));
});

test("phrases from the company's own contracts are added only when chosen", async () => {
  await open();
  server({
    "GET /api/holders": ({ params }) => (params.get("name") === "Harbor" ? [{ name: "HARBOR LLC", contracts: 4 }] : []),
    "POST /api/profile/from-contracts": () => ({
      contracts: 4,
      phrases: [
        { phrase: "service desk", yours: 2, all: 90 },
        { phrase: "oregon", yours: 1, all: 30 },
      ],
      naics: [{ code: "238160", yours: 4 }],
      examples: [],
    }),
    "POST /api/profile/preview": () => new Promise(() => {}),
    "PUT /api/profile": ({ body: { updated: _, ...profile } }) => store(profile),
  });
  await userEvent.click(screen.getByRole("button", { name: "Find our contracts" }));
  await userEvent.click(await screen.findByRole("button", { name: "Use HARBOR LLC" }));
  await userEvent.click(await screen.findByRole("button", { name: "Add service desk" }));
  await userEvent.click(screen.getByRole("button", { name: "Add Roofing Contractors" }));
  await userEvent.click(save());
  await waitFor(() => expect(stored).toMatchObject({ keywords: ["help desk"], record_words: ["service desk"], naics: ["238160"] }));
});

test("a company with no contracts is told so", async () => {
  await open();
  server({ "GET /api/holders": () => [], "POST /api/profile/preview": () => new Promise(() => {}) });
  await userEvent.click(screen.getByRole("button", { name: "Find our contracts" }));
  expect(await screen.findByText(/No contract here is held by “Harbor”/)).toBeTruthy();
});

test("words a model picks are added only when chosen", async () => {
  stored = { ...stored, summary: "We run help desks.", naics: ["238160"] };
  const model = { id: "ollama:a", label: "Small", local: true, host: "", max_chars: 24000, input_price: 0, output_price: 0 };
  const more = server({
    "GET /api/profile": () => stored,
    "GET /api/industries": () => ({ "238160": "Roofing Contractors" }),
    "GET /api/ai": () => ({ models: [model], choosers: [model], claude: false, ollama: true }),
    "POST /api/profile/preview": () => new Promise(() => {}),
    "POST /api/profile/words": () => ({
      read: 900,
      words: [
        { word: "tier 2", means: "second-level support", contracts: 12 },
        { word: "itsm", means: "IT service management", contracts: 5 },
      ],
    }),
    "PUT /api/profile": ({ body: { updated: _, ...profile } }) => store(profile),
  });
  await open();
  await userEvent.click(await screen.findByRole("button", { name: "Look for words" }));
  await userEvent.click(await screen.findByRole("button", { name: "Add tier 2" }));
  expect(more.find((r) => r.path === "/api/profile/words")?.body.model).toBe("ollama:a");
  await userEvent.click(save());
  await waitFor(() => expect(stored.record_words).toEqual(["tier 2"]));
  expect(screen.getByRole("button", { name: "Add itsm" })).toBeTruthy();
});

test("answers become examples, and a yes can add its industry", async () => {
  const ask = (id: string, outside: boolean) => ({ id, work: `${id} | category: A | industry: B`, description: id, agency: "", naics: "238160", industry: "B", outside });
  const more = server({
    "GET /api/profile": () => stored,
    "GET /api/industries": () => ({ "238160": "Roofing Contractors" }),
    "POST /api/profile/preview": () => new Promise(() => {}),
    "POST /api/profile/questions": ({ body }) => (body.asked.length ? [] : [ask("NURSES", false), ask("ROOFS", true), ask("BOATS", false)]),
    "PUT /api/profile": ({ body: { updated: _, ...profile } }) => store(profile),
  });
  await open();
  await userEvent.click(await screen.findByRole("button", { name: "Ask me" }));
  const about = async (what: string) => within(await screen.findByRole("group", { name: `Would you bid on ${what}` }));
  await userEvent.click((await about("NURSES")).getByRole("button", { name: "No" }));
  expect(screen.queryByRole("button", { name: /Add it to find/ })).toBeNull();
  await userEvent.click((await about("ROOFS")).getByRole("button", { name: "Yes" }));
  await userEvent.click(screen.getByRole("button", { name: /Add it to find/ }));
  await userEvent.click((await about("BOATS")).getByRole("button", { name: "Yes" }));
  await userEvent.click((await about("BOATS")).getByRole("button", { name: "Not sure" }));
  await userEvent.click(screen.getByRole("button", { name: "Ask more" }));
  expect(await screen.findByText("Nothing left to ask about.")).toBeTruthy();
  expect(more.filter((r) => r.path === "/api/profile/questions").at(-1)?.body.asked).toHaveLength(3);
  await userEvent.click(save());
  await waitFor(() =>
    expect(stored).toMatchObject({
      wanted: ["ROOFS | category: A | industry: B"],
      unwanted: ["NURSES | category: A | industry: B"],
      naics: ["238160"],
    }),
  );
});

test("contracts a company holds can be used as examples", async () => {
  await open();
  server({
    "GET /api/holders": () => [{ name: "HARBOR LLC", contracts: 2 }],
    "POST /api/profile/from-contracts": () => ({ contracts: 2, phrases: [], naics: [], examples: ["DESKS | category: A", "PHONES | category: A"] }),
    "POST /api/profile/preview": () => new Promise(() => {}),
  });
  await userEvent.click(screen.getByRole("button", { name: "Find our contracts" }));
  await userEvent.click(await screen.findByRole("button", { name: "Use HARBOR LLC" }));
  await userEvent.click(await screen.findByRole("button", { name: "Use 2 of yours as examples" }));
  await userEvent.click(screen.getByText("2 examples of work you would bid on"));
  await userEvent.click(screen.getByRole("button", { name: "Remove DESKS" }));
  expect(screen.getByText("1 example of work you would bid on")).toBeTruthy();
});
