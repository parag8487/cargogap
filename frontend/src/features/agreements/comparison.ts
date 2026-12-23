/** Which rows of the agreement comparison differ, and how a start rule reads. */

import type { Agreement } from "../../api/schema";
import { formatHours } from "../../lib/format";

export type ComparedRow = "rate" | "time" | "start";
type Operative = Agreement["operative"];

export function describeStartRule(terms: Operative): string[] {
  const delay = terms.nor_delay_hours?.value;
  const late = terms.late_nor_delay_hours?.value;
  if (terms.start_rule?.value === "nor_delay_or_discharge" && delay) {
    return [`NOR + ${formatHours(delay)}, or discharge if earlier`];
  }
  if (terms.start_rule?.value === "idd_conditional" && delay && late) {
    return [
      `In window: NOR + ${formatHours(delay)}`,
      `Late: NOR + ${formatHours(late)}`,
      "Discharge if earlier",
    ];
  }
  return [];
}

/**
 * Compare the charter with the sale. A side that is unreviewed or does not apply is not a
 * mismatch: it is a different problem, and the interface reports it separately.
 */
export function mismatchedRows(charter: Agreement, sale: Agreement): Set<ComparedRow> {
  const left = charter.operative;
  const right = sale.operative;
  const rows = new Set<ComparedRow>();
  if (left.applicability?.value !== "applicable" || right.applicability?.value !== "applicable") {
    return rows;
  }
  // The same number in another currency is another rate.
  if (
    differs(left.daily_rate?.value, right.daily_rate?.value) ||
    (left.currency && right.currency && left.currency.value !== right.currency.value)
  ) {
    rows.add("rate");
  }
  if (differs(left.allowed_hours?.value, right.allowed_hours?.value)) rows.add("time");
  const leftDelays = delays(left);
  const rightDelays = delays(right);
  if (
    leftDelays &&
    rightDelays &&
    (leftDelays.inWindow !== rightDelays.inWindow || leftDelays.late !== rightDelays.late)
  ) {
    rows.add("start");
  }
  return rows;
}

/**
 * Accepted versions of one agreement of which none replaces the other. None of them is in force
 * until a reviewer decides, which is not the same as nobody having accepted or read one.
 */
export function competingVersions({ documents }: Agreement): Agreement["documents"] {
  const accepted = documents.filter((document) => document.status === "accepted");
  const replaced = new Set(accepted.map((document) => document.supersedes_id));
  const live = accepted.filter(
    (document) => document.kind === "agreement" && !replaced.has(document.id),
  );
  return live.length > 1 ? live : [];
}

/** Say what the comparison shows. "No difference" is only claimed when every term was reviewed. */
export function summarise(charter: Agreement, sale: Agreement): string {
  if (sale.operative.applicability?.value === "not_applicable") {
    return "The sale gives no discharge demurrage recovery. Select a term to see its evidence.";
  }
  if (mismatchedRows(charter, sale).size > 0) {
    return "Marked terms differ between the charter and the sale. Select a term to see its evidence.";
  }
  const unclear = [charter, sale].find((agreement) => competingVersions(agreement).length > 0);
  if (unclear) {
    return `Several accepted versions of the ${unclear.role} agreement conflict, so it cannot be compared yet.`;
  }
  if (!isComparable(charter.operative) || !isComparable(sale.operative)) {
    return "Some charter or sale terms have not been reviewed, so they cannot be compared yet.";
  }
  return "The reviewed charter and sale terms do not differ. Select a term to see its evidence.";
}

function isComparable(terms: Operative): boolean {
  return Boolean(
    terms.applicability?.value === "applicable" &&
    terms.daily_rate &&
    terms.currency &&
    terms.allowed_hours &&
    delays(terms),
  );
}

/** The delay on each branch. A fixed delay is the same whether or not NOR met the window. */
function delays(terms: Operative): { inWindow: number; late: number } | null {
  const delay = terms.nor_delay_hours?.value;
  if (!terms.start_rule || !delay) return null;
  if (terms.start_rule.value === "nor_delay_or_discharge") {
    return { inWindow: Number(delay), late: Number(delay) };
  }
  const late = terms.late_nor_delay_hours?.value;
  return late ? { inWindow: Number(delay), late: Number(late) } : null;
}

function differs(left: string | undefined, right: string | undefined): boolean {
  return left !== undefined && right !== undefined && Number(left) !== Number(right);
}
