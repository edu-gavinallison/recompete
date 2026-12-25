import type { Model } from "./api";

/** The model to show. One that was picked and has gone is never swapped for another. */
export function chosenModel(models: Model[], picked: string): Model | undefined {
  return picked ? models.find((m) => m.id === picked) : models[0];
}

/** Where the company's text goes, in words that are true for this model. */
export function whereTextGoes(model: Model): string {
  if (model.local) return "Free. The text stays on this computer. Usually takes a minute or two.";
  if (model.host) return `Sends the text to ${model.host}, so it leaves this computer.`;
  return "Sends the text to Anthropic, which normally keeps it for 30 days.";
}
