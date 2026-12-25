import { useEffect, useRef, useState } from "react";
import type { Choice } from "../lib/api";
import { number } from "../lib/format";
import { Menu } from "./Menu";

export function SearchBox(props: { value: string; label: string; onChange: (v: string) => void }) {
  const [text, setText] = useState(props.value);
  const sent = useRef(props.value);
  const { onChange } = props;

  // Follow outside changes, such as Back or "Clear filters", without fighting typing.
  useEffect(() => {
    if (props.value !== sent.current) {
      sent.current = props.value;
      setText(props.value);
    }
  }, [props.value]);

  useEffect(() => {
    if (text === sent.current) return;
    const timer = setTimeout(() => {
      sent.current = text;
      onChange(text);
    }, 250);
    return () => clearTimeout(timer);
  }, [text, onChange]);

  return (
    <input
      id="search"
      className="search"
      type="search"
      value={text}
      placeholder={props.label}
      aria-label={props.label}
      autoComplete="off"
      spellCheck={false}
      onChange={(e) => setText(e.target.value)}
    />
  );
}

export function PickMany(props: {
  name: string;
  choices: (Omit<Choice, "count"> & { count?: number })[];
  selected: string[];
  format?: (value: string) => string;
  onChange: (values: string[]) => void;
}) {
  const [find, setFind] = useState("");
  const show = (c: { value: string; label?: string }) => c.label || (props.format?.(c.value) ?? c.value);
  const { selected } = props;
  const only = props.choices.find((c) => c.value === selected[0]);
  const summary =
    selected.length === 0
      ? props.name
      : selected.length === 1
        ? show(only ?? { value: selected[0] })
        : `${props.name}: ${selected.length}`;
  // One that was picked stays in the menu when this list has none of it, so it can be cleared.
  const missing = selected.filter((v) => !props.choices.some((c) => c.value === v));
  const choices = [...props.choices, ...missing.map((value) => ({ value, label: undefined, count: 0 }))];
  const visible = choices.filter((c) => show(c).toLowerCase().includes(find.toLowerCase()));

  return (
    <Menu
      title={props.name}
      className={selected.length ? "control set" : "control"}
      label={<span className="clip">{summary}</span>}
    >
      {props.choices.length > 8 && (
        <input
          className="find"
          type="search"
          placeholder={`Find in ${props.name.toLowerCase()}`}
          aria-label={`Find in ${props.name.toLowerCase()}`}
          value={find}
          onChange={(e) => setFind(e.target.value)}
        />
      )}
      <div className="choices">
        {visible.map((c) => (
          <label key={c.value}>
            <input
              type="checkbox"
              checked={selected.includes(c.value)}
              onChange={(e) =>
                props.onChange(
                  e.target.checked ? [...selected, c.value] : selected.filter((v) => v !== c.value),
                )
              }
            />
            <span>{show(c)}</span>
            {c.count !== undefined && <span className="count">{number(c.count)}</span>}
          </label>
        ))}
        {visible.length === 0 && <p className="quiet">Nothing matches “{find}”.</p>}
      </div>
      {selected.length > 0 && (
        <button type="button" className="link" onClick={() => props.onChange([])}>
          Clear {props.name.toLowerCase()}
        </button>
      )}
    </Menu>
  );
}

export function PickOne(props: {
  name: string;
  value: string;
  options: [value: string, label: string][];
  onChange: (value: string) => void;
}) {
  return (
    <select
      className={props.value && props.value !== props.options[0][0] ? "control set" : "control"}
      aria-label={props.name}
      value={props.value}
      onChange={(e) => props.onChange(e.target.value)}
    >
      {props.options.map(([value, label]) => (
        <option key={value} value={value}>
          {label}
        </option>
      ))}
    </select>
  );
}
