import { useEffect, useState } from "react";
import type { Draft } from "../lib/api";
import { clearDrafting, getDrafting, useDrafting } from "../lib/drafting";
import { EMPTY, useProfile } from "../lib/profile";
import { getUnsaved, setUnsaved } from "../lib/unsaved";
import { CompanyForm } from "./CompanyForm";
import { CompanyStart } from "./CompanyStart";

/** Create the profile from a website or document, or edit the one you have. */
export function Company() {
  const { data: saved } = useProfile();
  const [starting, setStarting] = useState(Boolean(getDrafting()) || (!saved && !getUnsaved()));
  const [draft, setDraft] = useState<Draft | null>(getUnsaved()?.draft ?? null);
  const before = getUnsaved()?.profile ?? saved ?? null;

  // Also when it was finished while another screen was open.
  const job = useDrafting();
  useEffect(() => {
    if (job?.stage !== "done" || !job.draft) return;
    setDraft(job.draft);
    setStarting(false);
    clearDrafting();
  }, [job]);

  if (starting) {
    return (
      <CompanyStart
        replacing={Boolean(before)}
        onCancel={
          before
            ? () => {
                clearDrafting();
                setStarting(false);
              }
            : undefined
        }
        onManual={() => {
          clearDrafting();
          setDraft(null);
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
