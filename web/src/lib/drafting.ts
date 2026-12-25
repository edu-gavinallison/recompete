import { useSyncExternalStore } from "react";
import { type Draft, type Model, type Reading, send } from "./api";

export type From = "website" | "document" | "words";

/** What was typed on the start screen. */
export interface Source {
  from: From;
  address: string;
  words: string;
}

/** A draft being written. Kept here so that opening another screen doesn't lose it. */
export interface Drafting {
  stage: "reading" | "writing" | "failed" | "done";
  source: Source;
  model: Model;
  reading?: Reading;
  problem?: string;
  draft?: Draft;
}

let current: Drafting | null = null;
const listeners = new Set<() => void>();
const warn = (e: BeforeUnloadEvent) => e.preventDefault();

export const getDrafting = () => current;

function set(next: Drafting | null) {
  // Closing or reloading the tab does lose it, so the browser asks first.
  if (next && next.stage !== "failed") window.addEventListener("beforeunload", warn);
  else window.removeEventListener("beforeunload", warn);
  current = next;
  for (const listener of listeners) listener();
}

export const clearDrafting = () => set(null);

/**
 * Reads the source, then has the model write the draft. The model is fixed when this starts: the
 * list can change while a website is read, and the text must only go where the person was told.
 */
export async function startDrafting(source: Source, model: Model, read: () => Promise<Reading>) {
  let job: Drafting = { stage: "reading", source, model };
  const step = (changes: Partial<Drafting>) => {
    if (current === job) set((job = { ...job, ...changes }));
  };
  set(job);
  try {
    const reading = await read();
    if (current !== job) return;
    step({ stage: "writing", reading });
    const draft = await send<Draft>("POST", "/api/profile/draft", { text: reading.text, model: model.id });
    step({ stage: "done", draft });
  } catch (error) {
    step({ stage: "failed", problem: (error as Error).message });
  }
}

export const useDrafting = () =>
  useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    getDrafting,
  );
