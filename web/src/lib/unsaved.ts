import { useSyncExternalStore } from "react";
import type { Draft, Profile, SavedProfile } from "./api";

/** Company edits that aren't saved yet. Kept here so that opening another screen doesn't lose them. */
export interface Unsaved {
  profile: Profile;
  /** The saved version these edits started from. */
  base: SavedProfile | null;
  draft: Draft | null;
  /** Settings carried over into the draft, until they are dismissed. */
  kept: string[];
}

let current: Unsaved | null = null;
const listeners = new Set<() => void>();
const warn = (e: BeforeUnloadEvent) => e.preventDefault();

export const getUnsaved = () => current;

export function setUnsaved(next: Unsaved | null) {
  if (current === next) return;
  // Closing or reloading the tab does lose them, so the browser asks first.
  if (next && !current) window.addEventListener("beforeunload", warn);
  if (!next) window.removeEventListener("beforeunload", warn);
  current = next;
  for (const listener of listeners) listener();
}

export const useUnsaved = () =>
  useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    getUnsaved,
  );
