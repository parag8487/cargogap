import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useCalculate, useCase } from "../../api/queries";
import type { CaseDetail } from "../../api/schema";
import {
  assessment,
  CAPABILITIES,
  CASE_ID,
  caseDetail,
  refetch,
  refusal,
  renderApp,
  serve,
  uuid,
} from "../../test-tools";
import { DecisionPanel } from "./DecisionPanel";

const CASE = `GET /cases/${CASE_ID}`;
const DECIDE = `POST /cases/${CASE_ID}/decisions`;
const CALCULATE = `POST /cases/${CASE_ID}/calculate`;

function Panel() {
  const detail = useCase(CASE_ID).data;
  const calculate = useCalculate(CASE_ID);
  if (!detail) return null;
  return (
    <>
      <button
        type="button"
        onClick={() => {
          calculate.mutate({ expected_revision: detail.revision, key: "key" });
        }}
      >
        Recalculate
      </button>
      <DecisionPanel detail={detail} capabilities={CAPABILITIES} scenarioActive={false} />
    </>
  );
}

const reason = () => screen.getByLabelText("Reason");
const choice = () => screen.getByLabelText(/^Refer to claims/);
const record = () => userEvent.click(screen.getByRole("button", { name: "Record decision" }));

/** A server that checks revisions the way the real one does. */
function start() {
  let current: CaseDetail = caseDetail({ revision: 5, assessment: assessment() });
  const move = () => {
    current = { ...current, revision: current.revision + 1 };
  };
  const checked = (body: unknown, json: unknown) => {
    if ((body as { expected_revision: number }).expected_revision !== current.revision) {
      return refusal(409, "This case changed since you opened it.");
    }
    move();
    return { json };
  };
  const calls = serve({
    [CASE]: () => ({ json: current }),
    [DECIDE]: (body) =>
      checked(body, {
        id: uuid(70),
        assessment_id: null,
        disposition: "referred_claims",
        rationale: "Look.",
        decided_by: "Local reviewer",
        created_at: "2030-01-20T00:00:00Z",
      }),
    [CALCULATE]: (body) =>
      checked(body, { status: "calculated", assessment: assessment(), blockers: [] }),
  });
  return {
    somebodyElseSaves: move,
    revisionsSent: () =>
      calls
        .filter((call) => call.route === DECIDE)
        .map((call) => (call.body as { expected_revision: number }).expected_revision),
  };
}

async function open(client?: Parameters<typeof renderApp>[1]) {
  const view = renderApp(<Panel />, client);
  await screen.findByRole("heading", { name: "Record a decision" });
  return view;
}

async function type() {
  await userEvent.click(choice());
  await userEvent.type(reason(), "Claims should see this.");
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("a decision", () => {
  it("is not recorded over a change it was opened before, until the person has been told", async () => {
    const server = start();
    const { client } = await open();

    server.somebodyElseSaves();
    await refetch(client);
    await type();
    await record();
    expect(await screen.findByRole("alert")).toHaveTextContent("This case changed");
    expect(reason()).toHaveValue("Claims should see this.");
    expect(choice()).toBeChecked();

    await record();
    expect(await screen.findByText("Decision recorded.")).toBeInTheDocument();
    expect(server.revisionsSent()).toEqual([5, 6]);
  });

  it("can follow a recalculation and another decision made on the same page", async () => {
    const server = start();
    await open();

    await userEvent.click(screen.getByRole("button", { name: "Recalculate" }));
    await type();
    await record();
    expect(await screen.findByText("Decision recorded.")).toBeInTheDocument();
    await type();
    await record();
    expect(await screen.findByText("Decision recorded.")).toBeInTheDocument();

    expect(server.revisionsSent()).toEqual([6, 7]);
  });

  it("is still there when the panel is opened again, with the revision it was written against", async () => {
    const server = start();
    const first = await open();
    await type();
    first.unmount();

    server.somebodyElseSaves();
    await refetch(first.client);
    await open(first.client);
    expect(reason()).toHaveValue("Claims should see this.");
    expect(choice()).toBeChecked();

    await record();
    expect(await screen.findByRole("alert")).toHaveTextContent("This case changed");
    expect(server.revisionsSent()).toEqual([5]);
  });

  it("is gone once it was recorded, even if the panel was closed before the answer", async () => {
    start();
    const first = await open();
    await type();
    await record();
    first.unmount();
    await vi.waitFor(() => {
      expect(first.client.isMutating()).toBe(0);
    });

    await open(first.client);

    expect(reason()).toHaveValue("");
    expect(choice()).not.toBeChecked();
  });
});
