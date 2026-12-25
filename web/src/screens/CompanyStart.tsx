import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { get, type Model, type Models, type Reading, readDocument, send } from "../lib/api";
import { type From, getDrafting, startDrafting, useDrafting } from "../lib/drafting";
import { number } from "../lib/format";
import { chosenModel, estimate, whereTextGoes } from "../lib/models";

const CHOICES: [From, string][] = [
  ["website", "Website"],
  ["document", "Document"],
  ["words", "Describe it"],
];

export function CompanyStart(props: {
  replacing: boolean;
  onManual: () => void;
  onCancel?: () => void;
}) {
  const [from, setFrom] = useState<From>(getDrafting()?.source.from ?? "website");
  const [address, setAddress] = useState(getDrafting()?.source.address ?? "");
  const [file, setFile] = useState<File | null>(null);
  const [words, setWords] = useState(getDrafting()?.source.words ?? "");
  const [picked, setPicked] = useState(localStorage.getItem("model") ?? "");
  const ai = useQuery({ queryKey: ["ai"], queryFn: () => get<Models>("/api/ai"), staleTime: 0 });
  const models = ai.data?.models ?? [];
  const model = chosenModel(models, picked);

  const job = useDrafting();
  const busy = job?.stage === "reading" || job?.stage === "writing";
  const ready =
    from === "website" ? address.trim().length > 3 : from === "document" ? file !== null : words.trim().length >= 200;

  const start = (model: Model) =>
    startDrafting({ from, address, words }, model, async () => {
      if (from === "website") return send<Reading>("POST", "/api/profile/read-website", { address });
      if (from === "document" && file) return readDocument(file);
      return { text: words, read: [], title: "" };
    });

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
                : `${whereTextGoes(model)}${estimate(model, from === "words" ? words.length : null)}`}
            </small>
          </label>
        )}

        {busy ? (
          <div className="working" role="status">
            <progress aria-label="Working" />
            <p>
              {job.stage === "reading"
                ? "Reading"
                : `Read ${number(job.reading?.text.length ?? 0)} characters${
                    (job.reading?.read.length ?? 0) > 1 ? ` from ${job.reading?.read.length} pages` : ""
                  }. ${job.model.label} is writing your profile.`}{" "}
              You can open other screens meanwhile.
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
        {job?.stage === "failed" && (
          <p className="problem" role="alert">
            {job.problem}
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
