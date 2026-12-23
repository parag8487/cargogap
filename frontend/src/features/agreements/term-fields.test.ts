import { describe, expect, it } from "vitest";

import { visibleFields } from "./term-fields";

const LATE = "late_nor_delay_hours";

describe("visibleFields", () => {
  it("asks for a late delay unless the start rule is fixed", () => {
    expect(visibleFields("sale", { start_rule: "idd_conditional" }, {})).toContain(LATE);
    expect(visibleFields("sale", {}, {})).toContain(LATE);
    expect(visibleFields("sale", { start_rule: "nor_delay_or_discharge" }, {})).not.toContain(LATE);
  });

  it("never hides a value that was read from the document", () => {
    const read = { start_rule: "nor_delay_or_discharge", late_nor_delay_hours: "24" };

    expect(visibleFields("sale", read, read)).toContain(LATE);
    expect(visibleFields("purchase", { daily_rate: "15000" }, { daily_rate: "15000" })).toContain(
      "daily_rate",
    );
  });

  it("leaves commercial terms out of a purchase without discharge demurrage", () => {
    expect(visibleFields("purchase", { applicability: "not_applicable" }, {})).toEqual([
      "applicability",
      "cargo_ref",
      "discharge_port",
    ]);
    expect(visibleFields("purchase", { applicability: "applicable" }, {})).toContain("daily_rate");
  });
});
