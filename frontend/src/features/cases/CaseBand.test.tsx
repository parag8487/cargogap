import { cleanup, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi, type MockInstance } from "vitest";

import type { Blocker, CaseDetail } from "../../api/schema";
import { assessment, blocker, caseDetail, renderApp } from "../../test-tools";
import { CaseBand } from "./CaseBand";

function show(detail: CaseDetail) {
  renderApp(
    <CaseBand detail={detail} scenario={null} readOnly={false} onResolve={() => undefined} />,
  );
}

const withBlockers = (...blockers: Blocker[]) =>
  caseDetail({ readiness: { ready: false, blockers } });

// React reports a repeated key as an error on the console.
let problems: MockInstance<typeof console.error>;
beforeEach(() => {
  problems = vi.spyOn(console, "error");
});
afterEach(() => {
  cleanup();
  expect(problems).not.toHaveBeenCalled();
  vi.restoreAllMocks();
});

it("says in words that the figures beside the note are out of date", () => {
  show({
    ...withBlockers(blocker()),
    assessment: assessment({
      run_no: 3,
      stale_at: "2030-01-21T00:00:00Z",
      stale_reason: "Terms changed",
    }),
  });

  expect(screen.getByText("Result 3 is out of date.")).toBeInTheDocument();
});

it("does not say so about a current result", () => {
  show(caseDetail({ assessment: assessment() }));

  expect(screen.getByText(/^Result 1, calculated/)).toBeInTheDocument();
  expect(screen.queryByText(/out of date/)).not.toBeInTheDocument();
});

it("shows blockers that read the same once, and counts them once", () => {
  const clause = blocker({ code: "unsupported_clause", role: "sale", message: "v1: Strikes." });

  show(withBlockers(clause, { ...clause }));

  expect(screen.getAllByRole("listitem")).toHaveLength(1);
  expect(screen.getByText("No definitive figure until this is settled")).toBeInTheDocument();
});

it("keeps blockers apart that differ in any word", () => {
  const clause = blocker({ message: "v1: Strikes." });

  show(withBlockers(clause, { ...clause, message: "v2: Strikes." }));

  const [first, second] = screen.getAllByRole("listitem");
  if (!first || !second) throw new Error("a blocker is missing");
  expect(within(first).getByText(/v1/)).toBeInTheDocument();
  expect(within(second).getByText(/v2/)).toBeInTheDocument();
  expect(screen.getByText(/these 2 points are settled/)).toBeInTheDocument();
});

it("says why the amounts differ, but only beside a current result", () => {
  const current = assessment();
  const reason = "The sale clock starts 30 h later than the charter clock.";
  current.trace.reason = reason;

  show(caseDetail({ assessment: current }));
  expect(screen.getByText(reason)).toBeInTheDocument();

  cleanup();
  show(caseDetail({ assessment: { ...current, stale_at: "2030-01-21T00:00:00Z" } }));
  expect(screen.queryByText(reason)).not.toBeInTheDocument();
});
