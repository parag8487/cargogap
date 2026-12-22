/** Keep the open case and view in the address bar, so reload, back and shared links work. */

import { useCallback, useSyncExternalStore } from "react";

export type View = "comparison" | "records";

export interface UrlState {
  caseId: string | null;
  view: View;
  documentId: string | null;
}

const CHANGE = "cargogap:navigate";

function subscribe(listener: () => void): () => void {
  window.addEventListener("popstate", listener);
  window.addEventListener(CHANGE, listener);
  return () => {
    window.removeEventListener("popstate", listener);
    window.removeEventListener(CHANGE, listener);
  };
}

export function parseUrlState(search: string): UrlState {
  const params = new URLSearchParams(search);
  return {
    caseId: params.get("case"),
    view: params.get("view") === "records" ? "records" : "comparison",
    documentId: params.get("document"),
  };
}

export function useUrlState(): [UrlState, (next: Partial<UrlState>) => void] {
  const search = useSyncExternalStore(subscribe, () => window.location.search);
  const state = parseUrlState(search);
  const navigate = useCallback((next: Partial<UrlState>) => {
    const merged = { ...parseUrlState(window.location.search), ...next };
    const params = new URLSearchParams();
    if (merged.caseId) params.set("case", merged.caseId);
    if (merged.view !== "comparison") params.set("view", merged.view);
    if (merged.documentId) params.set("document", merged.documentId);
    const query = params.toString();
    window.history.pushState(null, "", query ? `?${query}` : window.location.pathname);
    window.dispatchEvent(new Event(CHANGE));
  }, []);
  return [state, navigate];
}
