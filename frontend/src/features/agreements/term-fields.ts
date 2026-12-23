import type { Role, TermField } from "../../api/schema";
import { termFieldSchema } from "../../api/schema";

export type Draft = Partial<Record<TermField, string>>;

/**
 * The terms to show for review. A field that does not matter here is left out, unless a value for
 * it was read from the document: the reviewer has to see that value to approve or clear it.
 */
export function visibleFields(role: Role, values: Draft, read: Draft): TermField[] {
  return termFieldSchema.options.filter((field) => Boolean(read[field]) || matters(field));

  function matters(field: TermField): boolean {
    if (field === "applicability" || field === "cargo_ref" || field === "discharge_port") {
      return true;
    }
    if (role === "purchase" && values.applicability !== "applicable") return false;
    return field !== "late_nor_delay_hours" || values.start_rule !== "nor_delay_or_discharge";
  }
}
