import { describe, expect, it } from "vitest";

import type { Blocker, DocumentVersion } from "../../api/schema";
import { agreement, agreementDocument, blocker, flag, snapshot, uuid } from "../../test-tools";
import { documentToOpen } from "./blocker-target";

const approved = snapshot({}, { state: "approved" });
const base = agreementDocument({ id: uuid(11), label: "Sales agreement v1", approved });
const amendment = (changes: Partial<DocumentVersion>) =>
  agreementDocument({
    id: uuid(12),
    kind: "amendment",
    label: "Sales agreement amendment 1",
    approved,
    ...changes,
  });

function target(code: string, documents: DocumentVersion[], changes: Partial<Blocker> = {}) {
  return documentToOpen(blocker({ code, role: "sale", ...changes }), [
    agreement("charter", { documents: [agreementDocument({ id: uuid(99) })] }),
    agreement("sale", { documents }),
  ]);
}

describe("an unsupported clause", () => {
  it("opens the document in force that has it", () => {
    const amended = amendment({ flags: [flag()] });

    expect(target("unsupported_clause", [base, amended])).toBe(amended.id);
  });

  it("does not open a settled, undecided or rejected document", () => {
    const others = [
      amendment({ id: uuid(13), flags: [flag({ state: "dismissed" })] }),
      amendment({ id: uuid(14), flags: [flag()], status: "draft", operative: false }),
      amendment({ id: uuid(15), flags: [flag()], status: "rejected", operative: false }),
    ];
    const amended = amendment({ flags: [flag()] });

    expect(target("unsupported_clause", [base, ...others, amended])).toBe(amended.id);
  });

  it("opens the document that the blocker names when several have one", () => {
    const flagged = agreementDocument({ ...base, flags: [flag()] });
    const amended = amendment({ flags: [flag()] });
    const message = `${amended.label}: Some time may be excluded.`;

    expect(target("unsupported_clause", [flagged, amended], { message })).toBe(amended.id);
  });
});

describe("terms that were not reviewed", () => {
  it("opens the accepted document without approved terms", () => {
    const unread = amendment({ approved: null });
    const draft = amendment({ id: uuid(13), approved: null, status: "draft", operative: false });

    expect(target("terms_not_reviewed", [base, draft, unread])).toBe(unread.id);
  });

  it("prefers a document in force to one that was replaced", () => {
    const replaced = agreementDocument({ id: uuid(13), operative: false });
    const current = agreementDocument({ id: uuid(14), version_no: 2, supersedes_id: replaced.id });

    expect(target("terms_not_reviewed", [replaced, current])).toBe(current.id);
  });
});

describe("an agreement that was not accepted", () => {
  const waiting = (version_no: number) =>
    agreementDocument({
      id: uuid(20 + version_no),
      version_no,
      status: "draft",
      operative: false,
    });

  it("opens the newest version that still needs a decision", () => {
    const rejected = agreementDocument({
      id: uuid(13),
      version_no: 4,
      status: "rejected",
      operative: false,
    });

    expect(target("agreement_not_accepted", [waiting(1), waiting(3), waiting(2), rejected])).toBe(
      uuid(23),
    );
  });

  it("does not offer an amendment, which cannot settle it", () => {
    const newer = amendment({ version_no: 5, status: "draft", operative: false });

    expect(target("agreement_not_accepted", [waiting(1), newer])).toBe(uuid(21));
  });

  it("shows the records when every version was rejected", () => {
    const rejected = agreementDocument({ status: "rejected", operative: false });

    expect(target("agreement_not_accepted", [rejected])).toBeNull();
  });
});

describe("an amendment whose base was replaced", () => {
  it("opens the amendment, because that is what has to be withdrawn", () => {
    const orphan = (number: number) =>
      amendment({
        id: uuid(30 + number),
        label: `Sales agreement amendment ${number}`,
        operative: false,
      });
    const message = "Sales agreement amendment 2 is accepted, but its base is not in force.";

    expect(target("amendment_without_base", [base, orphan(1), orphan(2)], { message })).toBe(
      uuid(32),
    );
  });
});

describe("any other blocker", () => {
  it("opens the base document in force", () => {
    expect(target("missing_term", [amendment({}), base])).toBe(base.id);
  });

  it("shows the records when nothing is in force or the versions conflict", () => {
    expect(target("agreement_missing", [])).toBeNull();
    expect(target("conflicting_versions", [base, amendment({})])).toBeNull();
  });

  it("shows the records for the port events", () => {
    expect(target("missing_event", [base], { role: null })).toBeNull();
  });
});
