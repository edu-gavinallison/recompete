import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { get, type Grades, send } from "../lib/api";
import { number } from "../lib/format";
import { useProfile } from "../lib/profile";
import { Menu } from "./Menu";

const price = (cents: number) => (cents < 1.5 ? "about a cent" : `about ${Math.round(cents)} cents`);

/** Has Claude grade the contracts that fit, so the best come first. Costs money, so it only starts on a click. */
export function Grading() {
  const { data: profile } = useProfile();
  const client = useQueryClient();
  const { data: state } = useQuery({
    queryKey: ["grading"],
    queryFn: () => get<Grades>("/api/grading"),
    enabled: Boolean(profile),
    refetchInterval: (q) => (q.state.data?.running ? 5000 : false),
  });
  const start = useMutation({
    mutationFn: () => send<Grades>("POST", "/api/grading", {}),
    onSuccess: (now) => client.setQueryData(["grading"], now),
  });
  // New grades change the levels everywhere.
  const running = state?.running;
  const before = useRef(running);
  useEffect(() => {
    if (before.current && running === false)
      client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "grading" });
    before.current = running;
  }, [client, running]);

  if (!profile || !state) return null;
  const { waiting, graded } = state;
  const summary = profile.summary.trim() !== "";
  return (
    <Menu title="AI grades" label={running ? "Grading" : graded ? "Graded by AI" : "Grade with AI"}>
      {running ? (
        <p role="status">
          Claude is grading contracts. It usually takes a few minutes, and can take up to a day. You can keep working or
          close Recompete.
        </p>
      ) : !state.claude ? (
        <p>Set up Claude to have it grade how well each contract’s work fits you. The README says how.</p>
      ) : !summary ? (
        <p>Say what your company does first. The grades depend on it.</p>
      ) : waiting === 0 ? (
        <p>
          {graded ? "Every contract that fits has a grade. The best come first." : "No contracts fit your company yet."}
        </p>
      ) : (
        <>
          <p>
            Claude Haiku 5.5 reads what {number(waiting)} {graded ? "more contracts" : "contracts"} are for and
            grades how well the work fits you. The best then come first, also ones your words missed.
          </p>
          <p className="quiet">
            Sends your company’s description and phrases, and the contracts’ public descriptions, to Anthropic, which
            normally keeps them for 30 days. Costs {price(state.cents)}. If you change your description or phrases, all of
            them need grading again.
          </p>
          <button type="button" className="button primary" disabled={start.isPending} onClick={() => start.mutate()}>
            {start.isPending ? "Sending" : `Grade ${number(waiting)} contracts`}
          </button>
        </>
      )}
      {!running && state.problem && <p className="quiet">{state.problem}</p>}
      {start.error && (
        <p className="problem" role="alert">
          {start.error.message}
        </p>
      )}
    </Menu>
  );
}
