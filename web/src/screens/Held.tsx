import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { type FromContracts, type Holder, get, send } from "../lib/api";
import { number } from "../lib/format";

const contracts = (n: number) => `${number(n)} ${n === 1 ? "contract" : "contracts"}`;

/** Phrases and industries taken from contracts the company already holds. Nothing is added until it's chosen. */
export function Held(props: {
  name: string;
  keywords: string[];
  recordWords: string[];
  naics: string[];
  industries: Record<string, string>;
  onAdd: (changes: { record_words?: string[]; naics?: string[] }) => void;
}) {
  const [asked, setAsked] = useState("");
  const name = props.name.trim();
  const holders = useQuery({
    queryKey: ["holders", asked],
    queryFn: () => get<Holder[]>("/api/holders", new URLSearchParams({ name: asked })),
    enabled: asked !== "",
    retry: false,
  });
  const found = useMutation({
    mutationFn: (holder: string) =>
      send<FromContracts>("POST", "/api/profile/from-contracts", { names: [holder], keywords: [...props.keywords, ...props.recordWords] }),
  });
  const known = new Set([...props.keywords, ...props.recordWords].map((k) => k.toLowerCase()));
  const phrases = found.data?.phrases.filter((s) => !known.has(s.phrase)) ?? [];
  const codes = found.data?.naics.filter((s) => props.industries[s.code] && !props.naics.includes(s.code)) ?? [];
  const current = asked === name;

  return (
    <div className="field held">
      <div>
        <button
          type="button"
          className="button"
          disabled={name.length < 3 || holders.isFetching}
          onClick={() => {
            found.reset();
            setAsked(name);
          }}
        >
          {holders.isFetching ? "Looking" : "Find our contracts"}
        </button>
      </div>
      {name.length < 3 && <p className="quiet">Enter your company name first.</p>}
      {holders.error && <p className="problem">{holders.error.message}</p>}
      {current && holders.data?.length === 0 && (
        <p className="quiet">No contract here is held by “{asked}”. Try the legal name your contracts use.</p>
      )}
      {current && !!holders.data?.length && !found.data && (
        <>
          <span>Which one is yours?</span>
          <ul className="codes">
            {holders.data.map((h) => (
              <li key={h.name}>
                <span>
                  {h.name} <small>{contracts(h.contracts)}</small>
                </span>
                <button
                  type="button"
                  className="link"
                  aria-label={`Use ${h.name}`}
                  disabled={found.isPending}
                  onClick={() => found.mutate(h.name)}
                >
                  Use
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      {found.error && <p className="problem">{found.error.message}</p>}
      {current && found.data && (
        <>
          {phrases.length > 0 && (
            <>
              <span>Phrases from {contracts(found.data.contracts)}</span>
              <p className="quiet">Choose the ones that name your work. Skip any that don’t.</p>
              <ul className="offers">
                {phrases.map((s) => (
                  <li key={s.phrase}>
                    <button
                      type="button"
                      aria-label={`Add ${s.phrase}`}
                      title={`In ${number(s.yours)} of yours and ${number(s.all)} overall`}
                      disabled={props.recordWords.length >= 60}
                      onClick={() => props.onAdd({ record_words: [...props.recordWords, s.phrase] })}
                    >
                      + {s.phrase}
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
          {codes.length > 0 && (
            <>
              <span>Industries on those contracts</span>
              <ul className="codes">
                {codes.map((s) => (
                  <li key={s.code}>
                    <span className="code">{s.code}</span>
                    <span>
                      {props.industries[s.code]} <small>{contracts(s.yours)}</small>
                    </span>
                    <button
                      type="button"
                      className="link"
                      aria-label={`Add ${props.industries[s.code]}`}
                      onClick={() => props.onAdd({ naics: [...props.naics, s.code] })}
                    >
                      Add
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
          {!phrases.length && !codes.length && <p className="quiet">Nothing left to add from these contracts.</p>}
        </>
      )}
    </div>
  );
}
