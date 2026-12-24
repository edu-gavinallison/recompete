import { useProfile } from "../lib/profile";
import { useState } from "react";
import type { Draft } from "../lib/api";
import { EMPTY } from "../lib/profile";
import { CompanyForm } from "./CompanyForm";
import { CompanyStart } from "./CompanyStart";

/** Create the profile from a website or document, or edit the one you have. */
export function Company() {
  const { data: saved } = useProfile();
  const [starting, setStarting] = useState(!saved);
  const [draft, setDraft] = useState<Draft | null>(null);

  if (starting) {
    return (
      <CompanyStart
        replacing={Boolean(saved)}
        onCancel={saved ? () => setStarting(false) : undefined}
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
      key={draft ? "draft" : "saved"}
      saved={saved ?? null}
      initial={draft?.profile ?? saved ?? EMPTY}
      draft={draft}
      onStartOver={() => setStarting(true)}
      onSaved={() => setDraft(null)}
    />
  );
}
