/** Runtime-checked shapes of API responses. A mismatch fails loudly instead of rendering wrong. */

import { z } from "./zod";

const id = z.uuid();
const time = z.iso.datetime({ offset: true });
const decimal = z.string().regex(/^-?\d+(\.\d+)?$/);

export const roleSchema = z.enum(["purchase", "charter", "sale"]);
export const eventTypeSchema = z.enum([
  "nor_tendered",
  "idd_start",
  "idd_end",
  "discharge_commenced",
  "hoses_disconnected",
]);
export const termFieldSchema = z.enum([
  "applicability",
  "cargo_ref",
  "discharge_port",
  "currency",
  "daily_rate",
  "allowed_hours",
  "start_rule",
  "nor_delay_hours",
  "late_nor_delay_hours",
]);
const applicabilitySchema = z.enum(["applicable", "not_applicable", "unresolved"]);
const startRuleSchema = z.enum(["nor_delay_or_discharge", "idd_conditional"]);
const originSchema = z.enum(["sample", "manual", "pattern", "model"]);
const documentStatusSchema = z.enum(["draft", "accepted", "rejected"]);
const kindSchema = z.enum(["agreement", "amendment"]);
const reviewStatusSchema = z.enum([
  "open",
  "risk_accepted",
  "clarification_requested",
  "referred_contracts",
  "referred_claims",
]);

const blockerSchema = z.object({
  code: z.string(),
  message: z.string(),
  remedy: z.string(),
  role: roleSchema.nullable(),
  field: z.string().nullable(),
});

const evidenceSchema = z.object({
  span_id: id,
  document_id: id,
  ref: z.string(),
  page: z.number().int(),
  text: z.string(),
  origin: originSchema,
  corrected: z.boolean(),
  value_in_text: z.boolean(),
});

const spanSchema = z.object({
  id,
  ref: z.string(),
  page: z.number().int(),
  text: z.string(),
  x0: z.number(),
  y0: z.number(),
  x1: z.number(),
  y1: z.number(),
});

const valuesSchema = z.object({
  applicability: applicabilitySchema.nullable(),
  cargo_ref: z.string().nullable(),
  discharge_port: z.string().nullable(),
  currency: z.string().nullable(),
  daily_rate: decimal.nullable(),
  allowed_hours: decimal.nullable(),
  start_rule: startRuleSchema.nullable(),
  nor_delay_hours: decimal.nullable(),
  late_nor_delay_hours: decimal.nullable(),
});

const snapshotSchema = z.object({
  id,
  sequence_no: z.number().int(),
  origin: originSchema,
  state: z.enum(["candidate", "approved", "superseded"]),
  values: valuesSchema,
  evidence: z.partialRecord(termFieldSchema, evidenceSchema),
  rationale: z.string().nullable(),
  reviewed_by: z.string().nullable(),
  reviewed_at: time.nullable(),
  created_at: time,
});

const flagSchema = z.object({
  id,
  span_id: id.nullable(),
  code: z.string(),
  message: z.string(),
  origin: originSchema,
  state: z.enum(["open", "dismissed"]),
  resolved_by: z.string().nullable(),
  resolution: z.string().nullable(),
});

const toolCallSchema = z.object({
  tool: z.string(),
  ok: z.boolean(),
  elapsed_ms: z.number().optional(),
});

export const runSchema = z.object({
  id,
  method: originSchema,
  status: z.enum(["running", "succeeded", "failed"]),
  model_name: z.string().nullable(),
  schema_version: z.string(),
  started_at: time,
  elapsed_ms: z.number().nullable(),
  input_tokens: z.number().nullable(),
  output_tokens: z.number().nullable(),
  tool_trace: z.array(toolCallSchema),
  notes: z.array(z.string()),
  error_code: z.string().nullable(),
  error_message: z.string().nullable(),
});

const documentSchema = z.object({
  id,
  role: roleSchema,
  kind: kindSchema,
  version_no: z.number().int(),
  label: z.string(),
  status: documentStatusSchema,
  declared_status: z.enum(["accepted", "draft", "not_stated"]),
  operative: z.boolean(),
  amends_id: id.nullable(),
  supersedes_id: id.nullable(),
  filename: z.string(),
  byte_size: z.number().int(),
  page_count: z.number().int(),
  uploaded_by: z.string(),
  uploaded_at: time,
  status_by: z.string().nullable(),
  status_at: time.nullable(),
  status_reason: z.string().nullable(),
  acceptance_span_id: id.nullable(),
  suggested_acceptance_span_id: id.nullable(),
  flags: z.array(flagSchema),
  approved: snapshotSchema.nullable(),
  candidate: snapshotSchema.nullable(),
  last_run: runSchema.nullable(),
});

export const documentDetailSchema = documentSchema.extend({
  spans: z.array(spanSchema),
  snapshots: z.array(snapshotSchema),
});

const operativeTermSchema = z.object({
  value: z.string(),
  document_id: id,
  document_label: z.string(),
  evidence: evidenceSchema.nullable(),
});

const agreementSchema = z.object({
  role: roleSchema,
  documents: z.array(documentSchema),
  operative: z.partialRecord(termFieldSchema, operativeTermSchema),
});

export const eventSetSchema = z.object({
  id,
  version_no: z.number().int(),
  state: z.enum(["proposed", "confirmed", "superseded"]),
  source: z.enum(["sample", "sof_csv", "sof_json", "manual"]),
  source_name: z.string().nullable(),
  cargo_ref: z.string(),
  discharge_port: z.string(),
  nor_validity: z.enum(["valid", "disputed", "unreviewed"]),
  single_full_parcel: z.boolean(),
  continuous_time: z.boolean(),
  no_post_disconnection_delay: z.boolean(),
  basis: z.string().nullable(),
  created_by: z.string(),
  created_at: time,
  reviewed_by: z.string().nullable(),
  reviewed_at: time.nullable(),
  events: z.array(
    z.object({
      event: eventTypeSchema,
      original_text: z.string(),
      occurred_at: time,
      remark: z.string().nullable(),
    }),
  ),
});

const segmentSchema = z.object({
  kind: z.enum(["waiting", "free", "chargeable"]),
  start_at: time,
  end_at: time,
  hours: decimal,
});

const legSchema = z.object({
  role: roleSchema,
  applicability: applicabilitySchema,
  nor_timing: z.enum(["in_window", "late"]).nullable(),
  delay_hours: decimal.nullable(),
  clock_basis: z.enum(["nor_delay", "discharge_commenced"]).nullable(),
  start_at: time.nullable(),
  free_until: time.nullable(),
  end_at: time.nullable(),
  elapsed_hours: decimal.nullable(),
  allowed_hours: decimal.nullable(),
  excess_hours: decimal.nullable(),
  daily_rate: decimal.nullable(),
  amount: decimal.nullable(),
  segments: z.array(segmentSchema),
});

const traceSchema = z.object({
  legs: z.array(legSchema),
  events: z.record(eventTypeSchema, time.nullable()),
  explanation: z.array(z.string()),
  /** The sentence that names the cause. Results stored without it have none. */
  reason: z.string().nullish(),
  limitations: z.array(z.string()),
});

export const assessmentSchema = z.object({
  id,
  run_no: z.number().int(),
  rule_version: z.string(),
  currency: z.string(),
  outgoing_amount: decimal,
  incoming_amount: decimal.nullable(),
  signed_difference: decimal,
  uncovered_exposure: decimal,
  trace: traceSchema,
  created_by: z.string(),
  created_at: time,
  stale_at: time.nullable(),
  stale_reason: z.string().nullable(),
});

export const calculationSchema = z.object({
  status: z.enum(["calculated", "blocked"]),
  assessment: assessmentSchema.nullable(),
  blockers: z.array(blockerSchema),
});

export const scenarioSchema = z.object({
  status: z.enum(["calculated", "blocked"]),
  currency: z.string(),
  rule_version: z.string(),
  outgoing_amount: decimal.nullable(),
  incoming_amount: decimal.nullable(),
  signed_difference: decimal.nullable(),
  uncovered_exposure: decimal.nullable(),
  baseline_exposure: decimal.nullable(),
  blockers: z.array(blockerSchema),
  trace: traceSchema,
});

export const historySchema = z.object({
  current: assessmentSchema.nullable(),
  history: z.array(assessmentSchema),
});

export const narrativeSchema = z.object({
  paragraphs: z.array(z.string()),
  model_name: z.string(),
  elapsed_ms: z.number(),
  input_tokens: z.number().nullable(),
  output_tokens: z.number().nullable(),
  tool_trace: z.array(toolCallSchema),
});

export const decisionSchema = z.object({
  id,
  assessment_id: id.nullable(),
  disposition: reviewStatusSchema,
  rationale: z.string(),
  decided_by: z.string(),
  created_at: time,
});

export const auditSchema = z.object({
  id: z.number().int(),
  actor: z.string(),
  action: z.string(),
  summary: z.string(),
  reason: z.string().nullable(),
  created_at: time,
});

export const caseSummarySchema = z.object({
  id,
  label: z.string(),
  cargo_ref: z.string(),
  vessel: z.string(),
  discharge_port: z.string(),
  commodity: z.string(),
  mode: z.enum(["sample", "working"]),
  review_status: reviewStatusSchema,
  revision: z.number().int(),
  created_at: time,
  updated_at: time,
});

export const caseDetailSchema = caseSummarySchema.extend({
  agreements: z.array(agreementSchema),
  events: z.object({
    confirmed: eventSetSchema.nullable(),
    proposed: eventSetSchema.nullable(),
    history: z.array(eventSetSchema),
  }),
  readiness: z.object({ ready: z.boolean(), blockers: z.array(blockerSchema) }),
  assessment: assessmentSchema.nullable(),
  decisions: z.array(decisionSchema),
});

export const capabilitiesSchema = z.object({
  reviewer: z.string(),
  read_only: z.boolean(),
  live_extraction: z.boolean(),
  model_name: z.string().nullable(),
  max_upload_bytes: z.number().int(),
  /** In guest mode, how many days work is kept after its last change. */
  guest_days: z.number().int().nullable(),
});

export type Role = z.infer<typeof roleSchema>;
export type EventType = z.infer<typeof eventTypeSchema>;
export type TermField = z.infer<typeof termFieldSchema>;
export type Applicability = z.infer<typeof applicabilitySchema>;
export type StartRule = z.infer<typeof startRuleSchema>;
export type Origin = z.infer<typeof originSchema>;
export type DocumentStatus = z.infer<typeof documentStatusSchema>;
export type DocumentKind = z.infer<typeof kindSchema>;
export type ReviewStatus = z.infer<typeof reviewStatusSchema>;
export type Blocker = z.infer<typeof blockerSchema>;
export type Evidence = z.infer<typeof evidenceSchema>;
export type Span = z.infer<typeof spanSchema>;
export type TermValues = z.infer<typeof valuesSchema>;
export type Snapshot = z.infer<typeof snapshotSchema>;
export type Flag = z.infer<typeof flagSchema>;
export type ExtractionRun = z.infer<typeof runSchema>;
export type DocumentVersion = z.infer<typeof documentSchema>;
export type DocumentDetail = z.infer<typeof documentDetailSchema>;
export type OperativeTerm = z.infer<typeof operativeTermSchema>;
export type Agreement = z.infer<typeof agreementSchema>;
export type EventSet = z.infer<typeof eventSetSchema>;
export type Segment = z.infer<typeof segmentSchema>;
export type Leg = z.infer<typeof legSchema>;
export type Trace = z.infer<typeof traceSchema>;
export type Assessment = z.infer<typeof assessmentSchema>;
export type Scenario = z.infer<typeof scenarioSchema>;
export type Narrative = z.infer<typeof narrativeSchema>;
export type Decision = z.infer<typeof decisionSchema>;
export type AuditEvent = z.infer<typeof auditSchema>;
export type CaseSummary = z.infer<typeof caseSummarySchema>;
export type CaseDetail = z.infer<typeof caseDetailSchema>;
export type Capabilities = z.infer<typeof capabilitiesSchema>;
