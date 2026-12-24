import { useProfile } from "../lib/profile";
import { useUrl } from "../lib/url";

const OPTIONS = [
  { id: "fit", label: "Fits you", fit: 2 },
  { id: "possible", label: "Include possible", fit: 1 },
  { id: "all", label: "Everything", fit: null },
] as const;

/** Lists start with what fits the profile. Without a profile they show everything. */
export function useShow() {
  const { params } = useUrl();
  const { data: profile } = useProfile();
  const chosen = OPTIONS.find((o) => o.id === params.get("show")) ?? OPTIONS[0];
  const option = profile ? chosen : OPTIONS[2];
  return { id: option.id, fit: option.fit, hasProfile: Boolean(profile) };
}

export function Show() {
  const { update } = useUrl();
  const { id, hasProfile } = useShow();
  if (!hasProfile) return null;
  return (
    <div className="segments" role="group" aria-label="Show">
      {OPTIONS.map((o) => (
        <button
          key={o.id}
          type="button"
          aria-pressed={o.id === id}
          onClick={() => update({ show: o.id === "fit" ? null : o.id, page: null, id: null })}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
