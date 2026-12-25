// @vitest-environment jsdom
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test } from "vitest";
import type { Draft, Model } from "../lib/api";
import { clearDrafting } from "../lib/drafting";
import { EMPTY } from "../lib/profile";
import { setUnsaved } from "../lib/unsaved";
import { server, show } from "../test/render";
import { Company } from "./Company";
import { CompanyStart } from "./CompanyStart";

afterEach(() => {
  clearDrafting();
  setUnsaved(null);
});

const model = (id: string, changes: Partial<Model> = {}): Model => ({
  id, label: id, local: true, host: "", max_chars: 24_000, input_price: 0, output_price: 0, ...changes,
});
const claude = model("claude:big", { label: "Claude", local: false, max_chars: 120_000, input_price: 4, output_price: 20 });
const small = model("ollama:small", { label: "small" });
const start = () => show(<CompanyStart replacing={false} onManual={() => {}} />);

test("text goes to the model that was picked, even if it disappears while a website is read", async () => {
  let models = [claude, small];
  let finishReading = (_: unknown) => {};
  const sent = server({
    "GET /api/ai": () => ({ models, claude: true, ollama: true }),
    "POST /api/profile/read-website": () => new Promise((done) => (finishReading = done)),
    "POST /api/profile/draft": () => Response.json({ detail: "That model isn't available." }, { status: 422 }),
  });
  const { client } = start();
  await userEvent.selectOptions(await screen.findByLabelText(/Read it with/), "ollama:small");
  await userEvent.type(screen.getByLabelText(/Company website/), "acme.example");
  await userEvent.click(screen.getByRole("button", { name: "Write my profile" }));

  models = [claude]; // Ollama stops, and the list reloads after a data update
  await client.invalidateQueries();
  await screen.findByText(/isn’t available/);
  finishReading({ text: "We mow lawns. ".repeat(30), read: ["https://acme.example"], title: "" });

  await waitFor(() => expect(sent.some((r) => r.path === "/api/profile/draft")).toBe(true));
  expect(sent.filter((r) => r.path === "/api/profile/draft").map((r) => r.body.model)).toEqual(["ollama:small"]);
  await screen.findByRole("alert");
  expect((screen.getByRole("button", { name: "Write my profile" }) as HTMLButtonElement).disabled).toBe(true);
});

test("only a model that runs here is said to run here", async () => {
  server({
    "GET /api/ai": () => ({ models: [model("ollama:huge", { label: "huge", local: false, host: "ollama.com" })], claude: false, ollama: true }),
  });
  start();
  await screen.findByText("Sends the text to ollama.com, so it leaves this computer.");
  expect(screen.queryByText(/on this computer/)).toBeNull();
});

const levels = { strong: 0, good: 0, possible: 0 };
const drafted: Draft = {
  profile: { ...EMPTY, name: "Harbor Tech", keywords: ["help desk"], states: ["FL"] },
  services: [{ name: "Help desk", quote: "We run help desks", keywords: ["help desk"] }],
  certifications: [], states: [{ state: "FL", quote: "We serve Florida." }],
  unproven: ["Rockets"], unproven_certifications: ["8a"], unproven_states: ["GA"],
  clipped: false, codes_from_records: false,
};

test("a draft that finishes while another screen is open is kept, and shows its evidence", async () => {
  let finish = (_: unknown) => {};
  server({
    "GET /api/ai": () => ({ models: [small], claude: false, ollama: true }),
    "GET /api/profile": () => null,
    "GET /api/industries": () => ({}),
    "POST /api/profile/preview": () => ({ notices: levels, contracts: levels, keywords: {}, suggested_naics: [] }),
    "POST /api/profile/draft": () => new Promise((done) => (finish = done)),
  });
  const first = show(<Company />);
  await userEvent.click(await screen.findByRole("button", { name: "Describe it" }));
  await userEvent.type(screen.getByLabelText(/Describe the work/), "We run help desks. ".repeat(12));
  await screen.findByLabelText(/Read it with/);
  await userEvent.click(screen.getByRole("button", { name: "Write my profile" }));
  await screen.findByText(/small is writing your profile/);

  first.unmount();
  const second = show(<Company />, first.client);
  await screen.findByText(/small is writing your profile/); // still going
  second.unmount();
  finish(drafted);
  await new Promise((done) => setTimeout(done));

  show(<Company />, first.client);
  expect((await screen.findByLabelText<HTMLInputElement>("Company name")).value).toBe("Harbor Tech");
  const evidence = screen.getByText("Check this draft").closest("section")!.textContent;
  for (const said of ["We serve Florida.", "backed them up: Rockets", "say so: 8(a)", "work there: Georgia"])
    expect(evidence).toContain(said);
});
