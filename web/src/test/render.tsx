import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, vi } from "vitest";

// The page can scroll in a browser, but not here.
if (typeof window !== "undefined") {
  Element.prototype.scrollTo ??= () => {};
  Element.prototype.scrollIntoView ??= () => {};
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
  history.replaceState(null, "", "/");
});

export interface Sent {
  method: string;
  path: string;
  params: URLSearchParams;
  body: any; // whatever the screen sent
  signal?: AbortSignal | null;
}
type Answer = (request: Sent) => unknown | Promise<unknown>;

/** Stands in for the server. Answers by "METHOD /path", and records every request. */
export function server(answers: Record<string, Answer>) {
  const sent: Sent[] = [];
  vi.stubGlobal("fetch", async (address: string, init?: RequestInit) => {
    const url = new URL(address, "http://localhost");
    const json = typeof init?.body === "string" ? JSON.parse(init.body) : init?.body;
    const request = { method: init?.method ?? "GET", path: url.pathname, params: url.searchParams, body: json, signal: init?.signal };
    sent.push(request);
    const answer = answers[`${request.method} ${request.path}`];
    if (!answer) return Response.json({ detail: `No answer for ${request.method} ${request.path}` }, { status: 404 });
    const result = await answer(request);
    return result instanceof Response ? result : Response.json(result ?? null);
  });
  return sent;
}

export function show(
  screen: ReactNode,
  client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 60_000 } } }),
) {
  return { client, ...render(<QueryClientProvider client={client}>{screen}</QueryClientProvider>) };
}
