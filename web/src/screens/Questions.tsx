import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { type Profile, type Question, send } from "../lib/api";

export const MOST_EXAMPLES = 40;
/** Examples are kept as "description | category: … | industry: …". */
const short = (work: string) => work.split(" | category: ")[0];

type Changes = Pick<Partial<Profile>, "wanted" | "unwanted" | "naics">;

/** Asks about a few real contracts. The answers show AI what the company wants when it grades. */
export function Questions(props: {
  profile: Profile;
  industries: Record<string, string>;
  /** Ask at once, because the profile was just drafted. */
  asking: boolean;
  onChange: (changes: Changes) => void;
}) {
  const { profile: p, industries } = props;
  // The questions stay the same while the form is edited, so each round keeps the profile it began with.
  const [round, setRound] = useState<{ profile: Profile; asked: string[] } | null>(
    props.asking ? { profile: p, asked: [] } : null,
  );
  const [unsure, setUnsure] = useState<string[]>([]);
  const usable = p.keywords.length > 0 || p.naics.length > 0;
  const found = useQuery({
    queryKey: ["questions", round],
    queryFn: () => send<Question[]>("POST", "/api/profile/questions", round),
    enabled: round !== null && usable,
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
  const answer = (work: string, now: "yes" | "no" | "unsure") => {
    const without = (list: string[]) => list.filter((w) => w !== work);
    setUnsure(now === "unsure" ? [...without(unsure), work] : without(unsure));
    props.onChange({
      wanted: now === "yes" ? [...without(p.wanted), work] : without(p.wanted),
      unwanted: now === "no" ? [...without(p.unwanted), work] : without(p.unwanted),
    });
  };
  const questions = found.data ?? [];
  const answered = (q: Question) => p.wanted.includes(q.work) || p.unwanted.includes(q.work) || unsure.includes(q.work);
  const full = p.wanted.length >= MOST_EXAMPLES || p.unwanted.length >= MOST_EXAMPLES;
  const more = questions.length > 0 && questions.every(answered);

  return (
    <div className="field held">
      {questions.length > 0 && (
        <ul className="questions">
          {questions.map((q) => {
            const yes = p.wanted.includes(q.work);
            const missing = yes && q.outside && industries[q.naics] && !p.naics.some((c) => q.naics.startsWith(c));
            return (
              <li key={q.id}>
                <p>{q.description}</p>
                <small>
                  {[q.agency, q.industry].filter(Boolean).join(" · ")}
                </small>
                <div className="segments" role="group" aria-label={`Would you bid on ${q.description}`}>
                  {(
                    [
                      ["yes", "Yes", yes],
                      ["no", "No", p.unwanted.includes(q.work)],
                      ["unsure", "Not sure", unsure.includes(q.work)],
                    ] as const
                  ).map(([value, label, on]) => (
                    <button
                      key={value}
                      type="button"
                      aria-pressed={on}
                      disabled={full && value !== "unsure" && !answered(q)}
                      onClick={() => answer(q.work, value)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                {missing && (
                  <p className="quiet">
                    You don’t have this contract’s industry, {industries[q.naics]}.{" "}
                    <button type="button" className="link" onClick={() => props.onChange({ naics: [...p.naics, q.naics] })}>
                      Add it to find more like this
                    </button>
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {found.error && (
        <p className="problem" role="alert">
          {found.error.message}
        </p>
      )}
      {found.data?.length === 0 && <p className="quiet">Nothing left to ask about.</p>}
      {(!round || more || found.error) && (
        <div>
          <button
            type="button"
            className="button"
            disabled={!usable || full}
            onClick={() => {
              setRound({ profile: p, asked: [...(round?.asked ?? []), ...questions.map((q) => q.work)] });
              if (found.error) found.refetch();
            }}
          >
            {more ? "Ask more" : "Ask me"}
          </button>
        </div>
      )}
      {!usable && <p className="quiet">Add a phrase or an industry first.</p>}
      {found.isFetching && <p className="quiet">Choosing contracts to ask about</p>}
      {full && <p className="quiet">That’s as many examples as it keeps. Remove one to add another.</p>}
      <Examples title="would bid on" works={p.wanted} onChange={(wanted) => props.onChange({ wanted })} />
      <Examples title="wouldn’t bid on" works={p.unwanted} onChange={(unwanted) => props.onChange({ unwanted })} />
    </div>
  );
}

function Examples(props: { title: string; works: string[]; onChange: (works: string[]) => void }) {
  if (!props.works.length) return null;
  const n = props.works.length;
  return (
    <details>
      <summary>
        {n} {n === 1 ? "example" : "examples"} of work you {props.title}
      </summary>
      <ul className="codes examples">
        {props.works.map((work) => (
          <li key={work}>
            <span>{short(work)}</span>
            <button
              type="button"
              className="link"
              aria-label={`Remove ${short(work)}`}
              onClick={() => props.onChange(props.works.filter((w) => w !== work))}
            >
              Remove
            </button>
          </li>
        ))}
      </ul>
    </details>
  );
}
