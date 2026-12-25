import { expect, test } from "vitest";
import type { Model } from "./api";
import { chosenModel, estimate, whereTextGoes } from "./models";

const claude: Model = {
  id: "claude:big", label: "Claude", local: false, host: "", max_chars: 120_000, input_price: 4, output_price: 20,
};
const small: Model = { ...claude, id: "ollama:small", local: true, input_price: 0, output_price: 0 };

test("the cost counts all the text that can be sent", () => {
  expect(estimate(claude, null)).toBe(" Costs up to about 18 cents, depending on how much text there is.");
  expect(estimate(claude, 2_000)).toBe(" Costs about 6 cents.");
  expect(estimate(claude, 5_000_000)).toBe(" Costs about 18 cents.");
  expect(estimate(small, null)).toBe("");
});

test("a picked model is never swapped for another", () => {
  expect(chosenModel([claude, small], "")).toBe(claude);
  expect(chosenModel([claude, small], "ollama:small")).toBe(small);
  expect(chosenModel([claude], "ollama:small")).toBeUndefined();
});

test("each kind of model says where the text goes", () => {
  expect(whereTextGoes(small)).toContain("stays on this computer");
  expect(whereTextGoes({ ...small, local: false, host: "ollama.com" })).toContain("to ollama.com");
  expect(whereTextGoes(claude)).toContain("to Anthropic");
});
