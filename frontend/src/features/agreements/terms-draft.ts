/** What a reviewer typed into the terms form, kept so that leaving the document does not lose it. */

import {
  termFieldSchema,
  type DocumentVersion,
  type Snapshot,
  type TermField,
} from "../../api/schema";
import type { Draft } from "./term-fields";

export interface Unsaved {
  values: Draft;
  citations: Draft;
  rationale: string;
  dismissals: Record<string, string>;
  /** The revision of the case that the reviewer was looking at. */
  revision: number;
}

/** The reading a review starts from: the newest proposal, or else the approved terms. */
export function sourceOf(document: DocumentVersion): Snapshot | null {
  return document.candidate ?? document.approved;
}

/** A draft belongs to the reading it started from. A new proposal starts a new draft. */
export function termsDraftKey(document: DocumentVersion): string[] {
  return ["draft", document.id, sourceOf(document)?.id ?? "blank"];
}

export function valuesOf(snapshot: Snapshot | null): Draft {
  const draft: Draft = {};
  for (const field of termFieldSchema.options) {
    const value = snapshot?.values[field];
    if (value != null) draft[field] = value.replace(/^(\d+)\.00$/, "$1");
  }
  return draft;
}

export function citationsOf(snapshot: Snapshot | null): Draft {
  const draft: Draft = {};
  for (const field of termFieldSchema.options) {
    const evidence = snapshot?.evidence[field];
    if (evidence) draft[field] = evidence.span_id;
  }
  return draft;
}

/** Whether a new proposal would replace something the reviewer typed or chose. */
export function hasUnsavedTerms(document: DocumentVersion, draft: Unsaved | undefined): boolean {
  if (!draft) return false;
  const source = sourceOf(document);
  const written = [draft.rationale, ...Object.values(draft.dismissals)];
  return (
    termFieldSchema.options.some((field) => isChanged(source, draft, field)) ||
    written.some((text) => text.trim() !== "")
  );
}

/** Whether the reviewer changed a value or the paragraph cited for it. */
export function isChanged(
  source: Snapshot | null,
  { values, citations }: Pick<Unsaved, "values" | "citations">,
  field: TermField,
): boolean {
  return (
    (values[field]?.trim() ?? "") !== (valuesOf(source)[field] ?? "") ||
    citations[field] !== citationsOf(source)[field]
  );
}
