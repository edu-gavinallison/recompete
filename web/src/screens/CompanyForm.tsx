import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type KeyboardEvent, type ReactNode, useEffect, useState } from "react";
import { type Draft, type Levels, type Preview, type Profile, type SavedProfile, send } from "../lib/api";
import { number, parseMoney } from "../lib/format";
import { link } from "../lib/links";
import { EMPTY, STATES, STATUSES, sameProfile, stateName, statusLabel, useIndustries, withSettings } from "../lib/profile";
import { getUnsaved, setUnsaved } from "../lib/unsaved";
import { PickMany } from "../ui/Filters";
import { Held } from "./Held";
import { Questions } from "./Questions";
import { RecordWords } from "./RecordWords";

function useDelayed<T>(value: T, wait: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), wait);
    return () => clearTimeout(timer);
  }, [value, wait]);
  return settled;
}

export function CompanyForm(props: {
  saved: SavedProfile | null;
  /** What was on the form before, saved or not. */
  before: Profile;
  draft: Draft | null;
  onStartOver: () => void;
  onSaved: () => void;
}) {
  const client = useQueryClient();
  const { data: industries } = useIndustries();
  // A draft that's already being edited is in `before`, so only a new one is merged.
  const [{ profile: first, kept }] = useState(() =>
    props.draft && getUnsaved()?.draft !== props.draft
      ? withSettings(props.draft.profile, props.before)
      : { profile: props.before, kept: getUnsaved()?.kept ?? [] },
  );
  const [p, setP] = useState<Profile>(first);
  // The saved version these edits started from. Another window can save a newer one.
  const [base, setBase] = useState(() => (getUnsaved() ?? { base: props.saved }).base);
  // A new draft leaves gaps, so ask about them without waiting for a click.
  const [fresh] = useState(() => props.draft !== null && getUnsaved()?.draft !== props.draft);
  const [showKept, setShowKept] = useState(kept.length > 0);
  const set = (changes: Partial<Profile>) => setP({ ...p, ...changes });
  const settled = useDelayed(p, 350);
  const [sizes, setSizes] = useState(0); // starts the size boxes again
  const [unclear, setUnclear] = useState({ min: false, max: false });
  const usable = p.keywords.length > 0 || p.naics.length > 0;

  const preview = useQuery({
    queryKey: ["preview", settled],
    // Passing the signal stops the count for a version of the form that has since changed.
    queryFn: ({ signal }) => send<Preview>("POST", "/api/profile/preview", settled, signal),
    placeholderData: keepPreviousData,
    retry: false,
  });
  const save = useMutation({
    mutationFn: (sent: Profile) =>
      send<SavedProfile>("PUT", "/api/profile", { ...sent, updated: base?.updated ?? null }),
    onError: () => client.invalidateQueries({ queryKey: ["profile"] }),
    onSuccess: (saved, sent) => {
      // The server tidies what it saves, so show that unless something changed meanwhile.
      setP((now) => (now === sent ? saved : now));
      setBase(saved);
      client.setQueryData(["profile"], saved);
      client.invalidateQueries({
        predicate: (q) => ["overview", "facets", "notices", "notice", "contracts", "contract", "timeline"].includes(q.queryKey[0] as string),
      });
      props.onSaved();
    },
  });
  const changed = !sameProfile(p, base ?? EMPTY);
  const { saved } = props;
  const newer = saved !== null && saved.updated !== base?.updated;
  const showSaved = () => {
    setP(saved ?? EMPTY);
    setBase(saved);
    setSizes((n) => n + 1);
    setUnclear({ min: false, max: false });
    setShowKept(false);
    save.reset();
    props.onSaved();
  };
  useEffect(() => {
    if (newer && !changed && !save.isPending) showSaved();
  });
  const { draft } = props;
  useEffect(() => setUnsaved(changed ? { profile: p, base, draft, kept: showKept ? kept : [] } : null), [changed, p, base, draft, showKept, kept]);

  const counts = preview.data?.keywords ?? {};
  const suggested = (preview.data?.suggested_naics ?? []).filter((c) => !p.naics.includes(c));

  return (
    <div className="page company">
      <div className="pagehead">
        <h1>Company</h1>
        <button type="button" className="button" onClick={props.onStartOver}>
          Read a website or document
        </button>
      </div>

      <div className="form">
        {props.draft && <Evidence draft={props.draft} />}
        {props.draft && showKept && (
          <div className="note">
            <p>
              <strong>Kept from before:</strong> {kept.join("; ")}.
            </p>
            <p>
              <button
                type="button"
                className="link"
                onClick={() => {
                  const { record_words, exclude, wanted, unwanted, statuses, states, min_value, max_value } = props.draft?.profile ?? EMPTY;
                  set({ record_words, exclude, wanted, unwanted, statuses, states, min_value, max_value });
                  setSizes((n) => n + 1);
                  setUnclear({ min: false, max: false });
                  setShowKept(false);
                }}
              >
                Use only what the draft says
              </button>
            </p>
          </div>
        )}

        <Group title="About">
          <label className="field">
            <span>Company name</span>
            <input className="input" value={p.name} maxLength={120} onChange={(e) => set({ name: e.target.value })} />
          </label>
          <label className="field">
            <span>What it does</span>
            <textarea
              className="input"
              rows={3}
              maxLength={2000}
              value={p.summary}
              onChange={(e) => set({ summary: e.target.value })}
            />
          </label>
        </Group>

        <Group title="Contracts you hold" note="Contract records often use different words than a website does. Look up your company to see which ones they use for your work.">
          <Held name={p.name} keywords={p.keywords} recordWords={p.record_words} naics={p.naics} wanted={p.wanted} industries={industries ?? {}} looking={fresh} onAdd={(changes) => set(changes)} />
        </Group>

        <Group
          title="Work you would bid on"
          note="Short phrases a buyer would put in a title. The number is how many of the notices and contracts found use it, in a notice’s title or a contract’s description. Common other names count too, such as custodial for janitorial."
        >
          <Words
            label="Add a phrase"
            values={p.keywords}
            count={(k) => counts[k]}
            onChange={(keywords) => set({ keywords })}
          />
          <div className="field">
            <span>Leave out titles that mention</span>
            <Words label="Add a phrase to leave out" values={p.exclude} onChange={(exclude) => set({ exclude })} />
          </div>
        </Group>

        <Group title="Industries" note="Agencies tag each notice with one industry code. A shorter code covers everything under it.">
          <Industries codes={p.naics} names={industries ?? {}} onChange={(naics) => set({ naics })} />
          {suggested.length > 0 && p.keywords.length > 0 && (
            <div className="field">
              <span>Often used with your phrases</span>
              <ul className="codes">
                {suggested.map((code) => (
                  <li key={code}>
                    <span className="code">{code}</span>
                    <span>{industries?.[code] ?? "Unknown code"}</span>
                    <button
                      type="button"
                      className="link"
                      aria-label={`Add ${industries?.[code] ?? code}`}
                      onClick={() => set({ naics: [...p.naics, code] })}
                    >
                      Add
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Group>

        <Group
          title="Would you bid on these?"
          note="A website often leaves work out, so these are real contracts that might fit. Your answers are used when AI grades contracts, and a yes can point to an industry to add. Skip any you like."
        >
          <Questions profile={p} industries={industries ?? {}} asking={fresh} onChange={(changes) => set(changes)} />
        </Group>

        <Group
          title="Words contract records use"
          note="These count only in your industries, because the same words often mean something else in others. The number is how many of the notices and contracts found use each one."
        >
          <Words
            label="Add a word from contract records"
            values={p.record_words}
            count={(w) => preview.data?.record_words?.[w]}
            onChange={(record_words) => set({ record_words })}
          />
          <RecordWords profile={p} onAdd={(record_words) => set({ record_words })} />
        </Group>

        <Group
          title="Who can bid"
          note={
            p.statuses.length
              ? "Open notices reserved for other kinds of business are left out. Contract records don’t say who they were reserved for, so check each recompete."
              : "Nothing chosen, so notices reserved for any kind of business are shown."
          }
        >
          <div className="checks">
            {STATUSES.map(([id, label]) => (
              <label key={id}>
                <input
                  type="checkbox"
                  checked={p.statuses.includes(id)}
                  onChange={(e) =>
                    set({
                      statuses: !e.target.checked
                        ? p.statuses.filter((s) => s !== id)
                        : id === "large"
                          ? ["large"]
                          : [...p.statuses.filter((s) => s !== "large"), id],
                    })
                  }
                />
                {label}
              </label>
            ))}
          </div>
        </Group>

        <Group title="Place and size">
          <div className="field">
            <span>States where you work</span>
            <PickMany
              name="Any state"
              choices={STATES}
              selected={p.states}
              onChange={(states) => set({ states })}
            />
            <small>Most notices leave the place blank, so the text is checked too. Ones that never say still show, but not as Strong.</small>
          </div>
          <div className="pair" key={sizes}>
            <Dollars label="Smallest contract" value={p.min_value} onChange={(min_value, clear) => { set({ min_value }); setUnclear({ ...unclear, min: !clear }); }} />
            <Dollars label="Largest contract" value={p.max_value} onChange={(max_value, clear) => { set({ max_value }); setUnclear({ ...unclear, max: !clear }); }} />
          </div>
          <p className="quiet fine">Size applies to recompetes. Open notices rarely state a value.</p>
        </Group>
      </div>

      <aside className="panel finds">
        <div className="panelhead">
          <h2>What this finds</h2>
        </div>
        {usable && preview.data ? (
          <div className={preview.isPlaceholderData ? "stale" : undefined}>
            <Found label="Open and early notices" levels={preview.data.notices} />
            <Found label="Contracts near their end date" levels={preview.data.contracts} />
          </div>
        ) : preview.error ? (
          <p className="problem pad">{preview.error.message}</p>
        ) : usable ? (
          <p className="quiet pad">Counting</p>
        ) : (
          <p className="quiet pad">Add a phrase or an industry to see what fits.</p>
        )}
        <details className="pad">
          <summary>How fit is decided</summary>
          <p>
            <strong>Strong:</strong> your words in the title, and your industry.
          </p>
          <p>
            <strong>Good:</strong> your words in the title, or your industry plus your words in the text.
          </p>
          <p>
            <strong>Possible:</strong> your industry only, or several of your words in the text of a record with no
            industry.
          </p>
        </details>
        <div className="savebar">
          <button
            type="button"
            className="button primary"
            disabled={!usable || !changed || unclear.min || unclear.max || newer || save.isPending}
            onClick={() => save.mutate(p)}
          >
            {save.isPending ? "Saving" : "Save and match"}
          </button>
          {newer && changed ? (
            <p className="problem" role="alert">
              Your company was changed in another window.{" "}
              <button type="button" className="link" onClick={showSaved}>
                Show that version
              </button>{" "}
              or{" "}
              <button
                type="button"
                className="link"
                onClick={() => {
                  setBase(saved);
                  save.reset();
                }}
              >
                keep mine
              </button>
            </p>
          ) : save.error ? (
            <p className="problem" role="alert">
              {save.error.message}
            </p>
          ) : unclear.min || unclear.max ? (
            <p className="problem">Fix the contract size to save.</p>
          ) : !changed ? (
            <p role="status">
              Saved. <a {...link("/")}>See what fits</a>
            </p>
          ) : (
            <p className="quiet">
              {usable ? "Not saved yet. " : ""}
              {saved && (
                <button type="button" className="link" onClick={showSaved}>
                  Discard changes
                </button>
              )}
            </p>
          )}
        </div>
      </aside>
    </div>
  );
}

function Group(props: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="panel group">
      <div>
        <h2>{props.title}</h2>
        {props.note && <p className="quiet">{props.note}</p>}
      </div>
      <div className="fields">{props.children}</div>
    </section>
  );
}

function Found({ label, levels }: { label: string; levels: Levels }) {
  return (
    <div className="found">
      <p>
        <strong>{number(levels.strong + levels.good)}</strong> {label.toLowerCase()}
      </p>
      <small>
        {number(levels.strong)} strong, {number(levels.good)} good, plus {number(levels.possible)} possible
      </small>
    </div>
  );
}

function Words(props: {
  label: string;
  values: string[];
  count?: (value: string) => number | undefined;
  onChange: (values: string[]) => void;
}) {
  const [text, setText] = useState("");
  const add = () => {
    const known = new Set(props.values.map((v) => v.toLowerCase()));
    const fresh = text
      .split(/[,;\n]/)
      .map((v) => v.trim())
      .filter((v) => v.length > 1 && !known.has(v.toLowerCase()) && known.add(v.toLowerCase()));
    if (fresh.length) props.onChange([...props.values, ...fresh].slice(0, 60));
    setText("");
  };
  const key = (e: KeyboardEvent) => {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      add();
    }
  };
  return (
    <div className="words">
      {props.values.length > 0 && (
        <ul>
          {props.values.map((v) => {
            const n = props.count?.(v);
            return (
              <li key={v}>
                {v}
                {n !== undefined && <span className={n ? "count" : "count none"}>{number(n)}</span>}
                <button
                  type="button"
                  aria-label={`Remove ${v}`}
                  onClick={() => props.onChange(props.values.filter((o) => o !== v))}
                >
                  <svg viewBox="0 0 12 12" aria-hidden="true">
                    <path d="M2.5 2.5l7 7m0-7l-7 7" />
                  </svg>
                </button>
              </li>
            );
          })}
        </ul>
      )}
      <input
        className="input"
        value={text}
        placeholder={props.label}
        aria-label={props.label}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={key}
        onBlur={add}
      />
    </div>
  );
}

function Industries(props: { codes: string[]; names: Record<string, string>; onChange: (codes: string[]) => void }) {
  const [text, setText] = useState("");
  const find = text.trim().toLowerCase();
  const found =
    find.length > 1
      ? Object.entries(props.names)
          .filter(
            ([code, name]) =>
              !props.codes.includes(code) && (code.startsWith(find) || name.toLowerCase().includes(find)),
          )
          .slice(0, 8)
      : [];
  return (
    <div className="industries">
      <ul className="codes">
        {props.codes.map((code) => (
          <li key={code}>
            <span className="code">{code}</span>
            <span>{props.names[code] ?? "Unknown code"}</span>
            <button
              type="button"
              className="link"
              aria-label={`Remove ${props.names[code] ?? code}`}
              onClick={() => props.onChange(props.codes.filter((c) => c !== code))}
            >
              Remove
            </button>
          </li>
        ))}
      </ul>
      <input
        className="input"
        type="search"
        value={text}
        placeholder="Find an industry by name or code"
        aria-label="Find an industry by name or code"
        onChange={(e) => setText(e.target.value)}
      />
      {found.length > 0 && (
        <ul className="codes results">
          {found.map(([code, name]) => (
            <li key={code}>
              <button
                type="button"
                onClick={() => {
                  props.onChange([...props.codes, code]);
                  setText("");
                }}
              >
                <span className="code">{code}</span>
                <span>{name}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {find.length > 1 && !found.length && <p className="quiet">No industry matches “{text}”.</p>}
    </div>
  );
}

function Dollars(props: { label: string; value: number | null; onChange: (value: number | null, clear: boolean) => void }) {
  const [text, setText] = useState(props.value === null ? "" : number(props.value));
  const unclear = parseMoney(text) === undefined;
  return (
    <label className="field">
      <span>{props.label}</span>
      <span className="dollars">
        <input
          className="input"
          placeholder="Any"
          value={text}
          maxLength={24}
          aria-invalid={unclear || undefined}
          onChange={(e) => {
            setText(e.target.value);
            const value = parseMoney(e.target.value);
            props.onChange(value === undefined ? props.value : value, value !== undefined);
          }}
          onBlur={() => {
            const value = parseMoney(text);
            if (value != null) setText(number(value));
          }}
        />
      </span>
      {unclear && <small className="problem">Enter an amount such as 250,000, 250k or 1.5M.</small>}
    </label>
  );
}

/** What the AI based the draft on, so it can be checked before saving. */
function Evidence({ draft }: { draft: Draft }) {
  return (
    <section className="panel evidence">
      <div className="panelhead">
        <h2>Check this draft</h2>
      </div>
      <p className="pad">
        Each service comes with the sentence it was based on. Change anything below that isn’t right, then save.
        {draft.codes_from_records &&
          " The industry codes are the ones agencies most often use for these phrases."}
        {draft.unproven.length > 0 &&
          ` Dropped because nothing in the source backed them up: ${draft.unproven.join(", ")}. Add their phrases below if they’re right.`}
        {draft.unproven_certifications.length > 0 &&
          ` Not ticked, because the source doesn’t say so: ${draft.unproven_certifications.map(statusLabel).join(", ")}.`}
        {draft.unproven_states.length > 0 &&
          ` Not chosen, because the source doesn’t say you work there: ${draft.unproven_states.map(stateName).join(", ")}.`}
        {draft.states.length > 0 && " Choosing states hides work in other places."}
        {draft.clipped && " The source was long, so only the first part was read."}
      </p>
      <ul>
        {draft.services.map((s) => (
          <li key={s.name}>
            <strong>{s.name}</strong>
            <q>{s.quote}</q>
          </li>
        ))}
        {draft.certifications.map((c) => (
          <li key={c.status}>
            <strong>{statusLabel(c.status)}</strong>
            <q>{c.quote}</q>
          </li>
        ))}
        {draft.states.map((s) => (
          <li key={s.state}>
            <strong>{stateName(s.state)}</strong>
            <q>{s.quote}</q>
          </li>
        ))}
      </ul>
    </section>
  );
}
