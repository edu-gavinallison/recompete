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

export interface NoticeRow {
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
  versions: { id: string; title: string; type_label: string; posted: string; deadline: string }[];
}

export interface ContractRow {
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
}

export interface Contract extends Omit<ContractRow, "excerpt"> {
  description: string;
}

export interface Page<T> {
  total: number;
  page: number;
  page_size: number;
  items: T[];
}

export interface Choice {
  value: string;
  label?: string;
  count: number;
}

export interface Facets {
  notice_agencies: Choice[];
  notice_states: Choice[];
  set_asides: Choice[];
  contract_agencies: Choice[];
  contract_states: Choice[];
}

export interface Month {
  month: string;
  count: number;
  amount: number | null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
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

export const startSync = (key: string) => request(`/api/sync/${key}`, { method: "POST" });
