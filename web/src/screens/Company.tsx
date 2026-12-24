import { useState } from "react";
import type { Draft } from "../lib/api";
import { EMPTY, useProfile } from "../lib/profile";
import { getUnsaved, setUnsaved } from "../lib/unsaved";
import { CompanyForm } from "./CompanyForm";
import { CompanyStart } from "./CompanyStart";

/** Create the profile from a website or document, or edit the one you have. */
export function Company() {
  const { data: saved } = useProfile();
  const [starting, setStarting] = useState(!saved && !getUnsaved());
  const [draft, setDraft] = useState<Draft | null>(getUnsaved()?.draft ?? null);
  const before = getUnsaved()?.profile ?? saved ?? null;

  if (starting) {
    return (
      <CompanyStart
        replacing={Boolean(before)}
        onCancel={before ? () => setStarting(false) : undefined}
        onManual={() => {
          setDraft(null);
          setStarting(false);
        }}
        onDraft={(d) => {
          setDraft(d);
          setStarting(false);
        }}
      />
    );
  }
  return (
    <CompanyForm
      saved={saved ?? null}
      before={before ?? EMPTY}
      draft={draft}
      onStartOver={() => setStarting(true)}
      onSaved={() => {
        setUnsaved(null);
        setDraft(null);
      }}
    />
  );
}
