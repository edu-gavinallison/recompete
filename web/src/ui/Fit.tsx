import type { Fit as FitData, Level } from "../lib/api";
import { useIndustries } from "../lib/profile";

export const LEVELS: Record<Level, string> = { 3: "Strong", 2: "Good", 1: "Possible" };

/** Three steps and a word, so the level never depends on color. */
export function Fit({ level }: { level: Level | null }) {
  if (!level) return <span className="fit quiet">Not matched</span>;
  return (
    <span className="fit">
      <span className="steps" aria-hidden="true">
        {[1, 2, 3].map((step) => (
          <i key={step} className={step <= level ? "on" : ""} />
        ))}
      </span>
      {LEVELS[level]}
    </span>
  );
}

const words = (list: string[]) => new Intl.ListFormat("en", { type: "conjunction" }).format(list);

/** The rule that matched, in full. */
export function WhyItFits({ level, reasons, grade, source }: FitData & { source: "title" | "description" }) {
  const { data: industries } = useIndustries();
  if (!level || !reasons) return null;
  return (
    <section className="why" aria-label="Why it fits">
      <Fit level={level} />
      <ul>
        {grade != null && (
          <li>
            AI graded the work <strong>{grade} out of 100</strong> for your company
          </li>
        )}
        {reasons.title.length > 0 && (
          <li>
            The {source} mentions <strong>{words(reasons.title)}</strong>
          </li>
        )}
        {reasons.text.length > 0 && (
          <li>
            The {source === "title" ? "full text" : "service category"} mentions{" "}
            <strong>{words(reasons.text)}</strong>
          </li>
        )}
        {reasons.industry && (
          <li>
            Your industry: <strong>{industries?.[reasons.industry] ?? reasons.industry}</strong>
          </li>
        )}
        {reasons.place && (
          <li>
            {reasons.place === "unknown"
              ? "It doesn’t say where the work is"
              : `Rated lower because it doesn’t give a place, and its text mentions ${reasons.place}`}
          </li>
        )}
      </ul>
    </section>
  );
}
