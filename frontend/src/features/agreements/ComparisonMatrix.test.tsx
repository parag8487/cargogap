import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import { agreement, agreementDocument, caseDetail, uuid } from "../../test-tools";
import { ComparisonMatrix } from "./ComparisonMatrix";
import { EvidencePanel } from "./EvidencePanel";

const CONFLICT = [
  agreement("purchase"),
  agreement("charter"),
  agreement("sale", {
    documents: [
      agreementDocument({ operative: false }),
      agreementDocument({
        id: uuid(11),
        label: "Sales agreement v2",
        version_no: 2,
        operative: false,
      }),
    ],
  }),
];

/** The cells of the sale, from top to bottom. */
function saleColumn() {
  const [, ...rows] = screen.getAllByRole("row");
  return rows.map((row) => within(row).getAllByRole("cell")[1]?.textContent);
}

afterEach(cleanup);

it("says that accepted versions conflict, not that there are none or that none were reviewed", () => {
  render(<ComparisonMatrix agreements={CONFLICT} selection={null} onSelect={() => undefined} />);

  const cells = saleColumn();
  expect(cells.slice(0, 4)).toEqual(Array(4).fill("Versions conflict"));
  expect(cells[4]).toBe("Several accepted versions conflictSales agreement v1Sales agreement v2");
  expect(cells[5]).toBe("Versions conflict");
});

it("still says when nothing was accepted or reviewed", () => {
  render(
    <ComparisonMatrix
      agreements={caseDetail().agreements}
      selection={null}
      onSelect={() => undefined}
    />,
  );

  expect(saleColumn()).toEqual([
    ...Array<string>(4).fill("Not reviewed"),
    "None accepted",
    "No reviewed terms",
  ]);
});

it("explains the conflict beside the table as well", () => {
  render(
    <EvidencePanel
      detail={caseDetail({ agreements: CONFLICT })}
      selection={{ role: "sale", field: "start_rule" }}
      onDocument={() => undefined}
    />,
  );

  expect(screen.getByText(/Several accepted versions conflict/)).toBeInTheDocument();
  expect(screen.queryByText(/no reviewed value/)).not.toBeInTheDocument();
});
