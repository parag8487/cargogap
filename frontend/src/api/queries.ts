import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from "@tanstack/react-query";
import { useState } from "react";

import { ApiError, readFile, request, requestBlob } from "./client";
import {
  auditSchema,
  calculationSchema,
  capabilitiesSchema,
  caseDetailSchema,
  caseSummarySchema,
  decisionSchema,
  documentDetailSchema,
  eventSetSchema,
  historySchema,
  narrativeSchema,
  runSchema,
  scenarioSchema,
  type Capabilities,
  type CaseDetail,
  type CaseSummary,
  type DocumentDetail,
  type DocumentKind,
  type EventType,
  type Role,
  type Scenario,
  type TermField,
} from "./schema";
import { z } from "./zod";

export type ScenarioEvents = Partial<Record<EventType, string | null>>;

export function useCapabilities(): UseQueryResult<Capabilities> {
  return useQuery({
    queryKey: ["capabilities"],
    queryFn: ({ signal }) => request("/capabilities", capabilitiesSchema, { signal }),
    staleTime: Infinity,
  });
}

export function useCases(): UseQueryResult<CaseSummary[]> {
  return useQuery({
    queryKey: ["cases"],
    queryFn: ({ signal }) => request("/cases", z.array(caseSummarySchema), { signal }),
  });
}

export function useCase(caseId: string): UseQueryResult<CaseDetail> {
  return useQuery({
    queryKey: ["case", caseId],
    queryFn: ({ signal }) => request(`/cases/${caseId}`, caseDetailSchema, { signal }),
  });
}

export function useDocument(caseId: string, documentId: string): UseQueryResult<DocumentDetail> {
  return useQuery({
    queryKey: ["case", caseId, "document", documentId],
    queryFn: ({ signal }) =>
      request(`/cases/${caseId}/documents/${documentId}`, documentDetailSchema, { signal }),
  });
}

/** Page images never change, so each is fetched once. */
export function usePageImage(
  caseId: string,
  documentId: string,
  page: number,
): UseQueryResult<Blob> {
  return useQuery({
    queryKey: ["page", documentId, page],
    queryFn: ({ signal }) =>
      requestBlob(`/cases/${caseId}/documents/${documentId}/pages/${page}`, signal),
    staleTime: Infinity,
  });
}

export function useHistory(caseId: string) {
  return useQuery({
    queryKey: ["case", caseId, "history"],
    queryFn: ({ signal }) => request(`/cases/${caseId}/assessment`, historySchema, { signal }),
  });
}

export function useAudit(caseId: string) {
  return useQuery({
    queryKey: ["case", caseId, "audit"],
    queryFn: ({ signal }) => request(`/cases/${caseId}/audit`, z.array(auditSchema), { signal }),
  });
}

/** Ask the engine about changed events. The key includes the revision, so edits re-run it. */
export function useScenario(
  caseId: string,
  revision: number,
  events: ScenarioEvents | null,
): UseQueryResult<Scenario> {
  return useQuery({
    queryKey: ["case", caseId, "scenario", revision, events],
    queryFn: ({ signal }) =>
      request(`/cases/${caseId}/simulate`, scenarioSchema, {
        method: "POST",
        json: { events },
        signal,
      }),
    enabled: events !== null,
    placeholderData: keepPreviousData,
  });
}

/** A change to a case. Success and failure both refresh it, because a 409 means it moved on. */
function useCaseMutation<Input, Output>(
  caseId: string,
  run: (input: Input) => Promise<Output>,
  { savesChange = true } = {},
): UseMutationResult<Output, Error, Input> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (input: Input) => {
      const before = client.getQueryData<CaseDetail>(["case", caseId])?.revision;
      const output = await run(input);
      if (savesChange && before !== undefined) {
        // Each saved change raises the revision by one. If somebody else's came first, theirs has
        // this number and ours the next, which is not listed, so forms still notice.
        client.setQueryData<number[]>(["own", caseId], (own = []) => [...own, before + 1]);
      }
      return output;
    },
    onSettled: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ["case", caseId] }),
        client.invalidateQueries({ queryKey: ["cases"] }),
      ]),
  });
}

/**
 * The revision a form was opened with. Saving with the latest one instead would silently overwrite
 * a change made since then. A 409 tells the person about it, so the next attempt uses the newest
 * revision. Changes made on this page are no surprise, so they are stepped over.
 */
export function useOpenedRevision(detail: CaseDetail, openedWith = detail.revision) {
  const client = useQueryClient();
  const [opened, setOpened] = useState(openedWith);
  return {
    opened,
    expected: () => {
      const own = client.getQueryData<number[]>(["own", detail.id]) ?? [];
      let revision = opened;
      while (own.includes(revision + 1)) revision += 1;
      return revision;
    },
    /** For a mutation's onError, which runs once the case has been fetched again. */
    onError: (error: Error) => {
      if (!(error instanceof ApiError) || error.status !== 409) return;
      const latest = client.getQueryData<CaseDetail>(["case", detail.id]);
      if (latest) setOpened(latest.revision);
    },
  };
}

export function useLoadSample() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (fresh: boolean) =>
      request(`/samples/golden?fresh=${String(fresh)}`, caseSummarySchema, { method: "POST" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["cases"] }),
  });
}

export interface NewCase {
  label: string;
  cargo_ref: string;
  vessel: string;
  discharge_port: string;
  commodity: string;
}

export function useCreateCase() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: NewCase) =>
      request("/cases", caseSummarySchema, { method: "POST", json: input }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["cases"] }),
  });
}

export function useUpload(caseId: string) {
  return useCaseMutation(caseId, async (input: { role: Role; kind: DocumentKind; file: File }) => {
    const form = new FormData();
    form.set("role", input.role);
    form.set("kind", input.kind);
    form.set("file", await readFile(input.file));
    return request(`/cases/${caseId}/documents`, documentDetailSchema, { method: "POST", form });
  });
}

export function useExtract(caseId: string) {
  return useCaseMutation(caseId, (input: { document_id: string; method: "pattern" | "model" }) =>
    request(`/cases/${caseId}/extract`, runSchema, { method: "POST", json: input }),
  );
}

export interface TermsReview {
  expected_revision: number;
  document_id: string;
  based_on_id: string | null;
  values: Partial<Record<TermField, string>>;
  evidence: Partial<Record<TermField, string>>;
  rationale: string | null;
  dismissed_flags: { flag_id: string; reason: string }[];
}

export function useReviewTerms(caseId: string) {
  return useCaseMutation(caseId, (input: TermsReview) =>
    request(`/cases/${caseId}/terms/review`, z.object({ id: z.uuid() }), {
      method: "POST",
      json: input,
    }),
  );
}

export interface VersionReview {
  document_id: string;
  kind: DocumentKind;
  body: {
    expected_revision: number;
    decision: "accept" | "reject";
    acceptance_span_id: string | null;
    supersedes_id: string | null;
    rationale: string;
  };
}

export function useReviewVersion(caseId: string) {
  return useCaseMutation(caseId, ({ document_id, kind, body }: VersionReview) => {
    const collection = kind === "amendment" ? "amendments" : "documents";
    return request(`/cases/${caseId}/${collection}/${document_id}/review`, documentDetailSchema, {
      method: "POST",
      json: body,
    });
  });
}

export interface Attestations {
  nor_validity: "valid" | "disputed" | "unreviewed";
  single_full_parcel: boolean;
  continuous_time: boolean;
  no_post_disconnection_delay: boolean;
  basis: string;
}

export function useImportEvents(caseId: string) {
  return useCaseMutation(caseId, async (file: File) => {
    const form = new FormData();
    form.set("file", await readFile(file));
    return request(`/cases/${caseId}/events/import`, eventSetSchema, { method: "POST", form });
  });
}

export function useConfirmEvents(caseId: string) {
  return useCaseMutation(
    caseId,
    ({ id, ...body }: Attestations & { id: string; expected_revision: number }) =>
      request(`/cases/${caseId}/events/${id}/confirm`, eventSetSchema, {
        method: "POST",
        json: body,
      }),
  );
}

export function useRecordEvents(caseId: string) {
  return useCaseMutation(
    caseId,
    (
      input: Attestations & {
        expected_revision: number;
        cargo_ref: string;
        discharge_port: string;
        events: Partial<Record<EventType, string>>;
      },
    ) => request(`/cases/${caseId}/events`, eventSetSchema, { method: "POST", json: input }),
  );
}

export function useCalculate(caseId: string) {
  return useCaseMutation(caseId, (input: { expected_revision: number; key: string }) =>
    request(`/cases/${caseId}/calculate`, calculationSchema, {
      method: "POST",
      json: { expected_revision: input.expected_revision },
      headers: { "Idempotency-Key": input.key },
    }),
  );
}

/** Where a decision that is typed but not recorded is kept. */
export const decisionDraftKey = (caseId: string) => ["draft", caseId, "decision"];

export function useDecide(caseId: string) {
  const client = useQueryClient();
  return useCaseMutation(
    caseId,
    async (input: {
      expected_revision: number;
      assessment_id: string | null;
      disposition: string;
      rationale: string;
    }) => {
      const decision = await request(`/cases/${caseId}/decisions`, decisionSchema, {
        method: "POST",
        json: input,
      });
      // Here and not in the form, which may be closed before the answer arrives.
      client.removeQueries({ queryKey: decisionDraftKey(caseId) });
      return decision;
    },
  );
}

export function useExplain(caseId: string) {
  return useCaseMutation(
    caseId,
    () => request(`/cases/${caseId}/explain`, narrativeSchema, { method: "POST", json: {} }),
    { savesChange: false },
  );
}
