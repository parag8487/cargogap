import { describe, expect, it } from "vitest";

import type { Agreement, OperativeTerm, Role, TermField } from "../../api/schema";
import { agreementDocument, uuid } from "../../test-tools";
import { competingVersions, describeStartRule, mismatchedRows, summarise } from "./comparison";

const DOCUMENT = "7f1f1c0e-0000-4000-8000-000000000001";

function agreement(role: Role, values: Partial<Record<TermField, string>>): Agreement {
  const operative: Partial<Record<TermField, OperativeTerm>> = {};
  for (const [field, value] of Object.entries(values)) {
    operative[field as TermField] = {
      value,
      document_id: DOCUMENT,
      document_label: role,
      evidence: null,
    };
  }
  return { role, documents: [], operative };
}

const CHARTER = {
  applicability: "applicable",
  daily_rate: "20000.00",
  currency: "USD",
  allowed_hours: "36.00",
  start_rule: "nor_delay_or_discharge",
  nor_delay_hours: "6.00",
};
const SALE = {
  ...CHARTER,
  start_rule: "idd_conditional",
  late_nor_delay_hours: "36.00",
};

describe("mismatchedRows", () => {
  it("marks only the start rule in the golden case", () => {
    expect(mismatchedRows(agreement("charter", CHARTER), agreement("sale", SALE))).toEqual(
      new Set(["start"]),
    );
  });

  it("treats a window rule with the charter's delay on both branches as equal", () => {
    const aligned = agreement("sale", { ...SALE, late_nor_delay_hours: "6.00" });

    expect(mismatchedRows(agreement("charter", CHARTER), aligned)).toEqual(new Set());
  });

  it("marks rate and allowance differences on their own rows", () => {
    const sale = agreement("sale", { ...CHARTER, daily_rate: "18000.00", allowed_hours: "48" });

    expect(mismatchedRows(agreement("charter", CHARTER), sale)).toEqual(new Set(["rate", "time"]));
  });

  it("marks the rate when the same number is in another currency", () => {
    const sale = agreement("sale", { ...CHARTER, currency: "EUR" });

    expect(mismatchedRows(agreement("charter", CHARTER), sale)).toEqual(new Set(["rate"]));
  });

  it("does not call an unreviewed or inapplicable side a mismatch", () => {
    const charter = agreement("charter", CHARTER);

    expect(mismatchedRows(charter, agreement("sale", {}))).toEqual(new Set());
    expect(mismatchedRows(charter, agreement("sale", { applicability: "not_applicable" }))).toEqual(
      new Set(),
    );
  });
});

describe("describeStartRule", () => {
  it("states each rule with its own hours", () => {
    expect(describeStartRule(agreement("charter", CHARTER).operative)).toEqual([
      "NOR + 6 h, or discharge if earlier",
    ]);
    expect(describeStartRule(agreement("sale", SALE).operative)).toEqual([
      "In window: NOR + 6 h",
      "Late: NOR + 36 h",
      "Discharge if earlier",
    ]);
  });

  it("is empty when the rule is not reviewed", () => {
    expect(describeStartRule({})).toEqual([]);
  });
});

describe("summarise", () => {
  const charter = agreement("charter", CHARTER);

  it("never says terms agree when they have not been reviewed", () => {
    expect(summarise(agreement("charter", {}), agreement("sale", {}))).toMatch(/not been reviewed/);
    expect(summarise(charter, agreement("sale", {}))).toMatch(/not been reviewed/);
    const partial = agreement("sale", { ...CHARTER, start_rule: "idd_conditional" });
    expect(summarise(charter, partial)).toMatch(/not been reviewed/);
    const unpriced = agreement("sale", CHARTER);
    delete unpriced.operative.currency;
    expect(summarise(charter, unpriced)).toMatch(/not been reviewed/);
  });

  it("does not call another currency equal", () => {
    expect(summarise(charter, agreement("sale", { ...CHARTER, currency: "EUR" }))).toMatch(
      /^Marked terms differ/,
    );
  });

  it("says that versions conflict instead of calling them unreviewed", () => {
    const sale = { ...agreement("sale", {}), documents: twoAccepted() };

    expect(summarise(charter, sale)).toBe(
      "Several accepted versions of the sale agreement conflict, so it cannot be compared yet.",
    );
  });

  it("separates different, equal and inapplicable terms", () => {
    expect(summarise(charter, agreement("sale", SALE))).toMatch(/^Marked terms differ/);
    expect(summarise(charter, agreement("sale", CHARTER))).toMatch(/do not differ/);
    expect(summarise(charter, agreement("sale", { applicability: "not_applicable" }))).toMatch(
      /gives no discharge demurrage recovery/,
    );
  });
});

const twoAccepted = () => [
  agreementDocument({ operative: false }),
  agreementDocument({ id: uuid(11), version_no: 2, operative: false }),
];

describe("competingVersions", () => {
  const among = (documents: Agreement["documents"]) =>
    competingVersions({ ...agreement("sale", {}), documents }).map(
      (document) => document.version_no,
    );

  it("finds accepted versions that nobody ranked", () => {
    expect(among(twoAccepted())).toEqual([1, 2]);
  });

  it("does not count a replaced, rejected or undecided version, or an amendment", () => {
    const base = agreementDocument();
    const other = { id: uuid(11), version_no: 2 };

    expect(among([base, agreementDocument({ ...other, supersedes_id: base.id })])).toEqual([]);
    expect(among([base, agreementDocument({ ...other, status: "rejected" })])).toEqual([]);
    expect(among([base, agreementDocument({ ...other, status: "draft" })])).toEqual([]);
    expect(among([base, agreementDocument({ ...other, kind: "amendment" })])).toEqual([]);
    expect(among([])).toEqual([]);
  });
});
