/** Words for the values the API returns. */

import type {
  Applicability,
  DocumentStatus,
  EventType,
  Origin,
  ReviewStatus,
  Role,
  StartRule,
  TermField,
} from "../api/schema";

export const ROLE_LABELS: Record<Role, string> = {
  purchase: "Purchase",
  charter: "Charterparty",
  sale: "Sale",
};

export const FIELD_LABELS: Record<TermField, string> = {
  applicability: "Discharge demurrage",
  cargo_ref: "Cargo reference",
  discharge_port: "Discharge port",
  currency: "Currency",
  daily_rate: "Demurrage rate per day",
  allowed_hours: "Allowed time (hours)",
  start_rule: "Start rule",
  nor_delay_hours: "Delay after NOR (hours)",
  late_nor_delay_hours: "Delay after a late NOR (hours)",
};

export const APPLICABILITY_LABELS: Record<Applicability, string> = {
  applicable: "Applies",
  not_applicable: "Does not apply",
  unresolved: "Unresolved",
};

export const START_RULE_LABELS: Record<StartRule, string> = {
  nor_delay_or_discharge: "NOR plus a fixed delay, or discharge if earlier",
  idd_conditional: "Delay depends on the discharge window, or discharge if earlier",
};

export const EVENT_LABELS: Record<EventType, string> = {
  idd_start: "IDD window opens",
  idd_end: "IDD window closes",
  nor_tendered: "NOR tendered",
  discharge_commenced: "Discharge commenced",
  hoses_disconnected: "Hoses disconnected",
};

export const ORIGIN_LABELS: Record<Origin, string> = {
  sample: "Pre-reviewed sample",
  manual: "Entered by reviewer",
  pattern: "Pattern match, confirmed",
  model: "Model reading, confirmed",
};

export const STATUS_LABELS: Record<DocumentStatus, string> = {
  draft: "Not accepted",
  accepted: "Accepted",
  rejected: "Rejected",
};

export const REVIEW_LABELS: Record<ReviewStatus, string> = {
  open: "Open",
  risk_accepted: "Exposure accepted",
  clarification_requested: "Clarification needed",
  referred_contracts: "Referred to contracts",
  referred_claims: "Referred to claims",
};

const ALL_FIELDS: Record<string, string> = { ...FIELD_LABELS, ...EVENT_LABELS };

/** A field named by the server, in the words the interface uses for it. */
export function fieldLabel(field: string): string {
  return ALL_FIELDS[field] ?? field.replaceAll("_", " ");
}
