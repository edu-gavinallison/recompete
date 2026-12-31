export interface Progress {
  message: string;
  fraction: number | null;
}

export interface SourceStatus {
  key: string;
  label: string;
  progress: Progress | null;
  last_run: {
    status: "running" | "done" | "failed";
    message: string;
    finished: string | null;
    last_success?: string;
    added: number;
    changed: number;
    removed: number;
    total: number;
  } | null;
}

export type Level = 1 | 2 | 3;

/** Why a record fits the profile. Empty when it doesn't, or there is no profile. */
export interface Fit {
  level: Level | null;
  reasons: { title: string[]; text: string[]; industry: string; place?: string } | null;
  /** 0 to 100, for contracts AI has graded. It decides the level. */
  grade?: number | null;
}

/** Why a notice and a contract are linked. */
export interface Link {
  link: "named" | "likely";
  reasons: { words: string[]; holder: boolean; office: boolean; place: string; apart?: string };
}

export interface LinkedNotice extends Link {
  id: string;
  title: string;
  kind: NoticeRow["kind"];
  type_label: string;
  posted: string;
  deadline: string;
  deadline_utc: string;
}

export interface LinkedContract extends Link {
  id: string;
  description: string;
  psc_label: string;
  incumbent: string;
  amount: number | null;
  end_date: string;
}

export interface NoticeRow extends Fit {
  id: string;
  title: string;
  kind: "open" | "early" | "award" | "other";
  type_label: string;
  url: string;
  posted: string;
  deadline: string;
  deadline_utc: string;
  solicitation: string;
  agency: string;
  subagency: string;
  office: string;
  set_aside_code: string;
  set_aside: string;
  naics: string;
  psc: string;
  state: string;
  city: string;
  country: string;
  excerpt: string;
}

export interface Notice extends Omit<NoticeRow, "excerpt"> {
  description: string;
  award_number: string;
  award_amount: number | null;
  awardee: string;
  contact_name: string;
  contact_email: string;
  contact_phone: string;
  changes: { at: string; field: string; old: string; new: string }[];
  contracts: LinkedContract[];
  versions: { id: string; title: string; type_label: string; posted: string; deadline: string }[];
}

export interface ContractRow extends Fit {
  id: string;
  award_id: string;
  incumbent: string;
  url: string;
  start_date: string;
  end_date: string;
  amount: number | null;
  agency: string;
  subagency: string;
  funding_agency: string;
  funding_subagency: string;
  naics: string;
  naics_label: string;
  psc: string;
  psc_label: string;
  state: string;
  award_type: string;
  last_modified: string;
  excerpt: string;
  replacement_out: 0 | 1;
}

export interface Contract extends Omit<ContractRow, "excerpt" | "replacement_out"> {
  description: string;
  notices: LinkedNotice[];
}

export interface Page<T> {
  total: number;
  page: number;
  page_size: number;
  /** Matches when fit is ignored. Only given for a search, or when nothing fits. */
  everything: number | null;
  items: T[];
}

export interface Choice {
  value: string;
  label?: string;
  count: number;
}

/** Choices for the filter menus. The counts are for the list on screen. */
export interface NoticeFacets {
  agencies: Choice[];
  states: Choice[];
  set_asides: Choice[];
}

export type ContractFacets = Omit<NoticeFacets, "set_asides">;

export interface Month {
  month: string;
  count: number;
  amount: number | null;
}

export interface Overview {
  open: number;
  open_strong: number;
  open_new: number;
  due_soon: number;
  early: number;
  recompetes: { count: number; amount: number | null };
  closing: NoticeRow[];
  best: NoticeRow[];
  months: Month[];
  agencies: { value: string; count: number; amount: number | null }[];
}

export interface Profile {
  name: string;
  summary: string;
  keywords: string[];
  /** Words contract records use. They count only within the company's industries. */
  record_words: string[];
  exclude: string[];
  /** What contracts it won or would bid on are for, and ones it wouldn't. AI reads them when it grades. */
  wanted: string[];
  unwanted: string[];
  naics: string[];
  statuses: string[];
  states: string[];
  min_value: number | null;
  max_value: number | null;
}

export interface SavedProfile extends Profile {
  /** When it was saved, which also tells one saved version from another. */
  updated: string;
}

export interface Levels {
  strong: number;
  good: number;
  possible: number;
}

export interface Preview {
  notices: Levels;
  contracts: Levels;
  keywords: Record<string, number>;
  record_words: Record<string, number>;
  suggested_naics: string[];
}

/** A company in the contract records. */
export interface Holder {
  name: string;
  contracts: number;
}

/** What a company's own contracts suggest. `yours` counts those contracts. */
export interface FromContracts {
  contracts: number;
  phrases: { phrase: string; yours: number; all: number }[];
  naics: { code: string; yours: number }[];
  /** What the newest ones are for, to use as examples. */
  examples: string[];
}

/** A real contract to ask about. */
export interface Question {
  id: string;
  /** What it is for, as it is kept when the answer is yes or no. */
  work: string;
  description: string;
  agency: string;
  naics: string;
  industry: string;
  /** The profile doesn't find it. */
  outside: boolean;
}

/** Where grading stands. */
export interface Grades {
  claude: boolean;
  running: boolean;
  problem: string;
  /** Different work without a grade, and what grading it would cost. */
  waiting: number;
  cents: number;
  graded: number;
}

/** Words a model picked from contracts in the company's industries. `read` is how many it chose from. */
export interface Offered {
  read: number;
  words: { word: string; means: string; contracts: number }[];
}

export interface Reading {
  text: string;
  read: string[];
  title: string;
}

export interface Draft {
  profile: Profile;
  services: { name: string; quote: string; keywords: string[] }[];
  certifications: { status: string; quote: string }[];
  /** Where the text says the company works. An address alone doesn't count. */
  states: { state: string; quote: string }[];
  unproven_states: string[];
  unproven: string[];
  unproven_certifications: string[];
  clipped: boolean;
  codes_from_records: boolean;
}

export interface Model {
  id: string;
  label: string;
  /** True only when the text stays on this computer. */
  local: boolean;
  /** Who runs the model, when Ollama passes the text on to another computer. */
  host: string;
  max_chars: number;
  input_price: number;
  output_price: number;
}

export interface Models {
  models: Model[];
  /** Models for picking words from a list, which needs less than writing a draft. */
  choosers: Model[];
  claude: boolean;
  ollama: boolean;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch (error) {
    if (init?.signal?.aborted) throw error; // a newer request took its place
    throw new Error("Recompete isn't running. Start it again from your terminal.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(
      typeof body?.detail === "string" ? body.detail : `Something went wrong (${response.status}).`,
    );
  }
  return response.json();
}

export const get = <T>(path: string, params?: URLSearchParams) =>
  request<T>(params?.size ? `${path}?${params}` : path);

export const send = <T>(method: "POST" | "PUT", path: string, body: unknown, signal?: AbortSignal) =>
  request<T>(path, {
    method,
    signal,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

export const readDocument = (file: File) =>
  request<Reading>(`/api/profile/read-document?name=${encodeURIComponent(file.name)}`, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: file,
  });

export const startSync = (key: string) => request(`/api/sync/${key}`, { method: "POST" });
