// @vitest-environment jsdom
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { Model } from "../lib/api";
import { server, show } from "../test/render";
import { CompanyStart } from "./CompanyStart";

const model = (id: string, changes: Partial<Model> = {}): Model => ({
  id, label: id, local: true, host: "", max_chars: 24_000, input_price: 0, output_price: 0, ...changes,
});
const claude = model("claude:big", { label: "Claude", local: false, max_chars: 120_000, input_price: 4, output_price: 20 });
const small = model("ollama:small", { label: "small" });
const start = () => show(<CompanyStart replacing={false} onDraft={() => {}} onManual={() => {}} />);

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
