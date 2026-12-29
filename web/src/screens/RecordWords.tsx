import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { get, type Models, type Offered, type Profile, send } from "../lib/api";
import { number } from "../lib/format";
import { chooserCost, whereTextGoes } from "../lib/models";

/** Has a model pick words from contracts in the company's industries. Nothing is added until it's chosen. */
export function RecordWords({ profile, onAdd }: { profile: Profile; onAdd: (words: string[]) => void }) {
  const ai = useQuery({ queryKey: ["ai"], queryFn: () => get<Models>("/api/ai") });
  const models = ai.data?.choosers ?? [];
  const [picked, setPicked] = useState("");
  const model = models.find((m) => m.id === picked) ?? (picked ? undefined : models[0]);
  const found = useMutation({
    mutationFn: (id: string) => send<Offered>("POST", "/api/profile/words", { profile, model: id }),
  });
  const known = new Set([...profile.keywords, ...profile.record_words].map((w) => w.toLowerCase()));
  const left = found.data?.words.filter((w) => !known.has(w.word)) ?? [];
  const room = 60 - profile.record_words.length;
  const missing = !profile.summary.trim() ? "Say what your company does first." : !profile.naics.length ? "Add an industry first." : "";

  if (!ai.data) return null;
  if (!models.length)
    return <p className="quiet">With an AI model set up, Recompete can also look through contracts in your industries for words to add.</p>;
  return (
    <div className="field held">
      {models.length > 1 && (
        <label className="field">
          <span>Choose words with</span>
          <select
            className="input"
            value={model?.id ?? ""}
            disabled={found.isPending}
            onChange={(e) => setPicked(e.target.value)}
          >
            {!model && <option value="">Choose a model</option>}
            {models.map((m) => (
              <option key={m.id} value={m.id}>
                {m.label}
                {m.local ? " (on this computer)" : m.host && ` (${m.host})`}
              </option>
            ))}
          </select>
        </label>
      )}
      <div>
        <button
          type="button"
          className="button"
          disabled={!model || missing !== "" || found.isPending}
          onClick={() => model && found.mutate(model.id)}
        >
          {found.isPending ? "Looking" : "Look for words"}
        </button>
      </div>
      <p className="quiet">
        {missing ||
          (model &&
            `${model.label} reads what your company does, your phrases, and a list of words from contracts in your industries. ${whereTextGoes(model)}${chooserCost(model)}`)}
      </p>
      {found.error && (
        <p className="problem" role="alert">
          {found.error.message}
        </p>
      )}
      {found.data && left.length === 0 && <p className="quiet">Nothing left to add.</p>}
      {left.length > 0 && (
        <>
          <span>Picked from {number(found.data?.read ?? 0)} words</span>
          <p className="quiet">
            Add the ones that name your work. Skip any that don’t.{" "}
            {left.length <= room && (
              <button
                type="button"
                className="link"
                onClick={() => onAdd([...profile.record_words, ...left.map((w) => w.word)])}
              >
                Add all {left.length}
              </button>
            )}
          </p>
          <ul className="offers">
            {left.map((w) => (
              <li key={w.word}>
                <button
                  type="button"
                  aria-label={`Add ${w.word}`}
                  title={`In ${number(w.contracts)} contracts that fit on industry alone`}
                  disabled={room <= 0}
                  onClick={() => onAdd([...profile.record_words, w.word])}
                >
                  + {w.word} {w.means && w.means.toLowerCase() !== w.word && <small>{w.means}</small>}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
