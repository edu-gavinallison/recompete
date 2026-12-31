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

/** What choosing words costs. The list fills whatever the model can read. */
export function chooserCost(model: Model): string {
  if (!model.input_price) return "";
  const cents = ((model.max_chars / 3 + 1500) * model.input_price + 5000 * model.output_price) / 10_000;
  return cents <= 1 ? " Costs about a cent or less." : ` Costs up to about ${Math.ceil(cents)} cents.`;
}

/**
 * What a draft costs, or nothing for a model without a price. Roughly four characters to a token,
 * and about 2,500 tokens of answer. The length is null when the text hasn't been read yet.
 */
export function estimate(model: Model, length: number | null): string {
  if (!model.input_price) return "";
  const chars = Math.min(length ?? model.max_chars, model.max_chars);
  const cents = Math.ceil(((chars / 4 + 1500) * model.input_price + 2500 * model.output_price) / 10_000);
  const price = cents === 1 ? "1 cent" : `${cents} cents`;
  return length === null
    ? ` Costs up to about ${price}, depending on how much text there is.`
    : ` Costs about ${price}.`;
}
