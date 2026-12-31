import { useQuery } from "@tanstack/react-query";
import { get, type Profile, type SavedProfile } from "./api";
import { money } from "./format";

export const EMPTY: Profile = {
  name: "",
  summary: "",
  keywords: [],
  record_words: [],
  exclude: [],
  wanted: [],
  unwanted: [],
  naics: [],
  statuses: [],
  states: [],
  min_value: null,
  max_value: null,
};

export const useProfile = () =>
  useQuery({ queryKey: ["profile"], queryFn: () => get<SavedProfile | null>("/api/profile") });

export const useIndustries = () =>
  useQuery({
    queryKey: ["industries"],
    queryFn: () => get<Record<string, string>>("/api/industries"),
    staleTime: Number.POSITIVE_INFINITY,
  });

export const STATUSES: [id: string, label: string][] = [
  ["small", "Small business"],
  ["8a", "8(a)"],
  ["hubzone", "HUBZone"],
  ["sdvosb", "Service-disabled veteran-owned"],
  ["vosb", "Veteran-owned"],
  ["wosb", "Woman-owned"],
  ["edwosb", "Economically disadvantaged woman-owned"],
  ["native", "Native American-owned"],
  ["large", "Not a small business"],
];

export const statusLabel = (id: string) => STATUSES.find(([key]) => key === id)?.[1] ?? id;

const NAMES =
  "AL Alabama,AK Alaska,AZ Arizona,AR Arkansas,CA California,CO Colorado,CT Connecticut,DE Delaware," +
  "DC District of Columbia,FL Florida,GA Georgia,HI Hawaii,ID Idaho,IL Illinois,IN Indiana,IA Iowa," +
  "KS Kansas,KY Kentucky,LA Louisiana,ME Maine,MD Maryland,MA Massachusetts,MI Michigan,MN Minnesota," +
  "MS Mississippi,MO Missouri,MT Montana,NE Nebraska,NV Nevada,NH New Hampshire,NJ New Jersey," +
  "NM New Mexico,NY New York,NC North Carolina,ND North Dakota,OH Ohio,OK Oklahoma,OR Oregon," +
  "PA Pennsylvania,RI Rhode Island,SC South Carolina,SD South Dakota,TN Tennessee,TX Texas,UT Utah," +
  "VT Vermont,VA Virginia,WA Washington,WV West Virginia,WI Wisconsin,WY Wyoming,PR Puerto Rico," +
  "GU Guam,VI U.S. Virgin Islands,AS American Samoa,MP Northern Mariana Islands";

export const STATES = NAMES.split(",").map((s) => ({ value: s.slice(0, 2), label: s.slice(3) }));

export const stateName = (code: string) => STATES.find((s) => s.value === code)?.label ?? code;

/** Whether two profiles would find the same things. */
export const sameProfile = (a: Profile, b: Profile) =>
  (Object.keys(EMPTY) as (keyof Profile)[]).every((k) => JSON.stringify(a[k]) === JSON.stringify(b[k]));

/**
 * A draft says what the company does. Settings the source can't know, or didn't mention, stay as
 * they were, and `kept` lists them so they can be checked.
 */
export function withSettings(drafted: Profile, before: Profile | null): { profile: Profile; kept: string[] } {
  if (!before) return { profile: drafted, kept: [] };
  const profile = { ...drafted };
  const kept: string[] = [];
  if (before.record_words.length) {
    profile.record_words = before.record_words;
    kept.push(`contract words: ${before.record_words.join(", ")}`);
  }
  if (before.exclude.length) {
    profile.exclude = before.exclude;
    kept.push(`leave out ${before.exclude.join(", ")}`);
  }
  if (before.wanted.length || before.unwanted.length) {
    profile.wanted = before.wanted;
    profile.unwanted = before.unwanted;
    kept.push("your examples of contracts");
  }
  if (before.statuses.length) {
    const added = before.statuses.includes("large") ? [] : drafted.statuses;
    profile.statuses = [...new Set([...before.statuses, ...added])];
    if (before.statuses.some((s) => !drafted.statuses.includes(s)))
      kept.push(before.statuses.map(statusLabel).join(", "));
  }
  if (before.states.length) {
    profile.states = before.states;
    if (before.states.join() !== drafted.states.join()) kept.push(`states: ${before.states.map(stateName).join(", ")}`);
  }
  profile.min_value = before.min_value;
  profile.max_value = before.max_value;
  if (before.min_value !== null) kept.push(`smallest contract ${money(before.min_value)}`);
  if (before.max_value !== null) kept.push(`largest contract ${money(before.max_value)}`);
  return { profile, kept };
}
