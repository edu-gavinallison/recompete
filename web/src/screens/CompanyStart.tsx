import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { type Draft, get, type Model, type Models, type Reading, readDocument, send } from "../lib/api";
import { number } from "../lib/format";
import { chosenModel, whereTextGoes } from "../lib/models";

type From = "website" | "document" | "words";
const CHOICES: [From, string][] = [
  ["website", "Website"],
  ["document", "Document"],
  ["words", "Describe it"],
];

/** Roughly four characters to a token, and about 2,500 tokens of answer. */
function cost(model: Model, chars: number): string {
  const cents =
    ((Math.min(chars, model.max_chars) / 4 + 1500) * model.input_price + 2500 * model.output_price) / 10_000;
  return cents < 1 ? "under 1 cent" : `about ${Math.ceil(cents)} cents`;
}

export function CompanyStart(props: {
  replacing: boolean;
  onDraft: (draft: Draft) => void;
  onManual: () => void;
  onCancel?: () => void;
}) {
  const [from, setFrom] = useState<From>("website");
  const [address, setAddress] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [words, setWords] = useState("");
  const [picked, setPicked] = useState(localStorage.getItem("model") ?? "");
  const ai = useQuery({ queryKey: ["ai"], queryFn: () => get<Models>("/api/ai"), staleTime: 0 });
  const models = ai.data?.models ?? [];
  const model = chosenModel(models, picked);

  const read = useMutation({
    mutationFn: async (): Promise<Reading> => {
      if (from === "website") return send("POST", "/api/profile/read-website", { address });
      if (from === "document" && file) return readDocument(file);
      return { text: words, read: [], title: "" };
    },
  });
  const write = useMutation({
    mutationFn: (sent: { text: string; model: Model }) =>
      send<Draft>("POST", "/api/profile/draft", { text: sent.text, model: sent.model.id }),
    onSuccess: props.onDraft,
  });
  const busy = read.isPending || write.isPending;
  const ready =
    from === "website" ? address.trim().length > 3 : from === "document" ? file !== null : words.trim().length >= 200;
  const error = read.error ?? write.error;

  // The model is fixed when the button is pressed. The list can change while a website is read,
  // and the text must only go where the person was told it would.
  const start = async (model: Model) => {
    write.reset();
    const found = await read.mutateAsync().catch(() => null);
    if (found) write.mutate({ text: found.text, model });
  };

  return (
    <div className="page start">
      <div className="pagehead">
        <h1>{props.replacing ? "Read a new source" : "What does your company do?"}</h1>
        {props.onCancel && (
          <button type="button" className="button" onClick={props.onCancel} disabled={busy}>
            Cancel
          </button>
        )}
      </div>
      <form
        className="panel startform"
        onSubmit={(e) => {
          e.preventDefault();
          if (ready && model && !busy) start(model);
        }}
      >
        <div className="segments" role="group" aria-label="Where to read from">
          {CHOICES.map(([id, label]) => (
            <button key={id} type="button" aria-pressed={from === id} disabled={busy} onClick={() => setFrom(id)}>
              {label}
            </button>
          ))}
        </div>

        {from === "website" && (
          <label className="field">
            <span>Company website</span>
            <input
              className="input"
              inputMode="url"
              autoComplete="url"
              placeholder="example.com"
              value={address}
              disabled={busy}
              onChange={(e) => setAddress(e.target.value)}
            />
            <small>Reads the home page and up to five pages about your services.</small>
          </label>
        )}
        {from === "document" && (
          <label className="field">
            <span>Capability statement, brochure or past proposal</span>
            <input
              className="input"
              type="file"
              accept=".pdf,.docx,.txt,.md"
              disabled={busy}
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
            <small>PDF, Word (.docx) or text, up to 15 MB. The file isn’t kept.</small>
          </label>
        )}
        {from === "words" && (
          <label className="field">
            <span>Describe the work you do or want</span>
            <textarea
              className="input"
              rows={7}
              value={words}
              disabled={busy}
              placeholder="We mow and maintain grounds, trim trees and clear snow at federal sites in Colorado…"
              onChange={(e) => setWords(e.target.value)}
            />
            <small>
              {words.trim().length < 200
                ? `A few sentences is enough. ${200 - words.trim().length} more characters to go.`
                : "Mention services, certifications and places if they matter."}
            </small>
          </label>
        )}

        {ai.isPending && <p className="quiet">Looking for AI models</p>}
        {ai.data && models.length === 0 && <NoModels ai={ai.data} onRetry={() => ai.refetch()} />}
        {models.length > 0 && (
          <label className="field">
            <span>Read it with</span>
            <select
              className="input"
              value={model?.id ?? ""}
              disabled={busy}
              onChange={(e) => {
                setPicked(e.target.value);
                localStorage.setItem("model", e.target.value);
              }}
            >
              {!model && <option value="">Choose a model</option>}
              {models.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                  {m.local ? " (on this computer)" : m.host && ` (${m.host})`}
                </option>
              ))}
            </select>
            <small>
              {!model
                ? "The model you used before isn’t available. Start Ollama again, or choose another."
                : model.local || model.host
                  ? whereTextGoes(model)
                  : `${whereTextGoes(model)} Costs ${cost(model, from === "words" ? words.length : 40_000)} or less.`}
            </small>
          </label>
        )}

        {busy ? (
          <div className="working" role="status">
            <progress aria-label="Working" />
            <p>
              {read.isPending
                ? "Reading"
                : `Read ${number(read.data?.text.length ?? 0)} characters${
                    (read.data?.read.length ?? 0) > 1 ? ` from ${read.data?.read.length} pages` : ""
                  }. ${write.variables?.model.label ?? "The model"} is writing your profile.`}
            </p>
          </div>
        ) : (
          <div className="actions">
            <button type="submit" className="button primary" disabled={!ready || !model}>
              Write my profile
            </button>
            {!props.replacing && (
              <button type="button" className="link" onClick={props.onManual}>
                Fill it in myself
              </button>
            )}
          </div>
        )}
        {error && !busy && (
          <p className="problem" role="alert">
            {error.message}
          </p>
        )}
      </form>
      <p className="quiet">You review everything before it’s used, and you can change it at any time.</p>
    </div>
  );
}

function NoModels({ ai, onRetry }: { ai: Models; onRetry: () => void }) {
  return (
    <div className="note">
      <p>
        <strong>No AI model is ready.</strong> Start Ollama to use a free model on this computer, or connect
        Claude by running <code>ant auth login</code> or setting <code>ANTHROPIC_API_KEY</code> before you start
        Recompete.
      </p>
      <p>
        You can also fill in the profile yourself. {!ai.ollama && "Nothing else in the app needs AI."}{" "}
        <button type="button" className="link" onClick={onRetry}>
          Check again
        </button>
      </p>
    </div>
  );
}
