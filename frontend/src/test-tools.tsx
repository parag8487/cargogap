/** Records and a stand-in server for component tests. Each test changes only what it is about. */

import { QueryClientProvider, type QueryClient } from "@tanstack/react-query";
import { act, render } from "@testing-library/react";
import type { ReactNode } from "react";
import { vi } from "vitest";

import { createQueryClient } from "./api/query-client";
import type {
  Agreement,
  Assessment,
  Blocker,
  Capabilities,
  CaseDetail,
  DocumentDetail,
  EventSet,
  Evidence,
  Flag,
  Role,
  Snapshot,
  Span,
} from "./api/schema";

const MADE = "2030-01-20T00:00:00Z";

export const uuid = (number: number) =>
  `00000000-0000-4000-8000-${String(number).padStart(12, "0")}`;

export const CASE_ID = uuid(1);

export const CAPABILITIES: Capabilities = {
  reviewer: "Local reviewer",
  read_only: false,
  live_extraction: false,
  model_name: null,
  max_upload_bytes: 10 * 1024 * 1024,
  guest_days: null,
};

export function span(changes: Partial<Span> = {}): Span {
  return {
    id: uuid(20),
    ref: "p1.4",
    page: 1,
    text: "Demurrage is USD 20,000 per day.",
    x0: 0,
    y0: 0,
    x1: 1,
    y1: 1,
    ...changes,
  };
}

export function evidence(changes: Partial<Evidence> = {}): Evidence {
  const { id, ref, page, text } = span();
  return {
    span_id: id,
    document_id: uuid(10),
    ref,
    page,
    text,
    origin: "pattern",
    corrected: false,
    value_in_text: true,
    ...changes,
  };
}

export function snapshot(
  values: Partial<Snapshot["values"]> = {},
  changes: Partial<Snapshot> = {},
): Snapshot {
  return {
    id: uuid(30),
    sequence_no: 1,
    origin: "pattern",
    state: "candidate",
    values: {
      applicability: null,
      cargo_ref: null,
      discharge_port: null,
      currency: null,
      daily_rate: null,
      allowed_hours: null,
      start_rule: null,
      nor_delay_hours: null,
      late_nor_delay_hours: null,
      ...values,
    },
    evidence: {},
    rationale: null,
    reviewed_by: null,
    reviewed_at: null,
    created_at: MADE,
    ...changes,
  };
}

export function flag(changes: Partial<Flag> = {}): Flag {
  return {
    id: uuid(40),
    span_id: null,
    code: "time_exception",
    message: "Some time may be excluded or charged at a reduced rate.",
    origin: "pattern",
    state: "open",
    resolved_by: null,
    resolution: null,
    ...changes,
  };
}

export function agreementDocument(changes: Partial<DocumentDetail> = {}): DocumentDetail {
  return {
    id: uuid(10),
    role: "sale",
    kind: "agreement",
    version_no: 1,
    label: "Sales agreement v1",
    status: "accepted",
    declared_status: "accepted",
    operative: true,
    amends_id: null,
    supersedes_id: null,
    filename: "sale.pdf",
    byte_size: 2048,
    page_count: 1,
    uploaded_by: "Local reviewer",
    uploaded_at: MADE,
    status_by: null,
    status_at: null,
    status_reason: null,
    acceptance_span_id: null,
    suggested_acceptance_span_id: null,
    flags: [],
    approved: null,
    candidate: null,
    last_run: null,
    spans: [span()],
    snapshots: [],
    ...changes,
  };
}

export function agreement(role: Role, changes: Partial<Agreement> = {}): Agreement {
  return { role, documents: [], operative: {}, ...changes };
}

export function blocker(changes: Partial<Blocker> = {}): Blocker {
  return {
    code: "missing_event",
    message: "NOR tendered: no time is recorded.",
    remedy: "Supply the statement of facts entry.",
    role: null,
    field: null,
    ...changes,
  };
}

export function eventSet(changes: Partial<EventSet> = {}): EventSet {
  const times = {
    nor_tendered: "2030-01-10T00:00:00Z",
    discharge_commenced: "2030-01-12T00:00:00Z",
    hoses_disconnected: "2030-01-19T00:00:00Z",
  } as const;
  return {
    id: uuid(50),
    version_no: 1,
    state: "confirmed",
    source: "sof_csv",
    source_name: "facts.csv",
    cargo_ref: "CG-001",
    discharge_port: "Port Meridian",
    nor_validity: "valid",
    single_full_parcel: true,
    continuous_time: true,
    no_post_disconnection_delay: true,
    basis: "Stipulated.",
    created_by: "Local reviewer",
    created_at: MADE,
    reviewed_by: "Local reviewer",
    reviewed_at: MADE,
    events: Object.entries(times).map(([event, time]) => ({
      event: event as keyof typeof times,
      original_text: time,
      occurred_at: time,
      remark: null,
    })),
    ...changes,
  };
}

export function assessment(changes: Partial<Assessment> = {}): Assessment {
  return {
    id: uuid(60),
    run_no: 1,
    rule_version: "1",
    currency: "USD",
    outgoing_amount: "145000.00",
    incoming_amount: "120000.00",
    signed_difference: "25000.00",
    uncovered_exposure: "25000.00",
    trace: {
      legs: [],
      events: {
        nor_tendered: null,
        idd_start: null,
        idd_end: null,
        discharge_commenced: null,
        hoses_disconnected: null,
      },
      explanation: [],
      limitations: [],
    },
    created_by: "Local reviewer",
    created_at: MADE,
    stale_at: null,
    stale_reason: null,
    ...changes,
  };
}

export function caseDetail(changes: Partial<CaseDetail> = {}): CaseDetail {
  return {
    id: CASE_ID,
    label: "Sample",
    cargo_ref: "CG-001",
    vessel: "MT Halden Crest",
    discharge_port: "Port Meridian",
    commodity: "Crude oil",
    mode: "working",
    review_status: "open",
    revision: 5,
    created_at: MADE,
    updated_at: MADE,
    agreements: [agreement("purchase"), agreement("charter"), agreement("sale")],
    events: { confirmed: null, proposed: null, history: [] },
    readiness: { ready: true, blockers: [] },
    assessment: null,
    decisions: [],
    ...changes,
  };
}

export interface Call {
  route: string;
  body: unknown;
}

/** What the server answers to one route, such as "POST /cases/1/decisions". */
type Answer = (body: unknown) => { status?: number; json: unknown };

/** Stand in for the server. Returns every request in order. */
export function serve(answers: Record<string, Answer>): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", (url: string, init: RequestInit = {}) => {
    const route = `${init.method ?? "GET"} ${url.replace(/^\/api/, "")}`;
    const body: unknown = typeof init.body === "string" ? JSON.parse(init.body) : init.body;
    calls.push({ route, body });
    const answer = answers[route];
    if (!answer) return Promise.reject(new TypeError(`Nothing answers ${route}`));
    const { status = 200, json } = answer(body);
    return Promise.resolve(new Response(JSON.stringify(json), { status }));
  });
  return calls;
}

export const refusal = (status: number, message: string) => ({
  status,
  json: { error: { code: "refused", message, fields: [] } },
});

/** Render with a query client that a test can reuse, as if the reader left and came back. */
export function renderApp(node: ReactNode, client: QueryClient = createQueryClient()) {
  const view = render(node, {
    wrapper: ({ children }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    ),
  });
  return { ...view, client };
}

/** Fetch everything on the page again, as happens in the background, and let the page show it. */
export async function refetch(client: QueryClient): Promise<void> {
  await act(async () => {
    await client.refetchQueries({ type: "all" });
    await new Promise((resolve) => setTimeout(resolve, 10));
  });
}
