import { cleanup, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { createQueryClient } from "../../api/query-client";
import type { Capabilities, DocumentDetail } from "../../api/schema";
import {
  agreementDocument,
  CAPABILITIES,
  CASE_ID,
  caseDetail,
  evidence,
  refetch,
  refusal,
  renderApp,
  serve,
  snapshot,
  span,
  uuid,
} from "../../test-tools";
import { DocumentReview } from "./DocumentReview";

const DOCUMENT = agreementDocument({
  status: "draft",
  approved: snapshot(
    { daily_rate: "20000.00" },
    { state: "approved", evidence: { daily_rate: evidence() }, reviewed_by: "Local reviewer" },
  ),
});
const READ = `GET /cases/${CASE_ID}/documents/${DOCUMENT.id}`;
const EXTRACT = `POST /cases/${CASE_ID}/extract`;

/** The document page, on a server that proposes a rate of 18,000 when it is asked to read. */
async function open(document: DocumentDetail = DOCUMENT, capabilities: Partial<Capabilities> = {}) {
  let current = document;
  let broken = false;
  const calls = serve({
    [READ]: () => (broken ? refusal(500, "Something went wrong.") : { json: current }),
    [`GET /cases/${CASE_ID}/documents/${document.id}/pages/1`]: () => ({ json: "image" }),
    [EXTRACT]: () => {
      current = {
        ...document,
        candidate: snapshot(
          { daily_rate: "18000.00" },
          { id: uuid(31), evidence: { daily_rate: evidence() } },
        ),
      };
      return {
        json: {
          id: uuid(80),
          method: "pattern",
          status: "succeeded",
          model_name: null,
          schema_version: "1",
          started_at: "2030-01-20T00:00:00Z",
          elapsed_ms: 1,
          input_tokens: null,
          output_tokens: null,
          tool_trace: [],
          notes: [],
          error_code: null,
          error_message: null,
        },
      };
    },
  });
  const client = createQueryClient();
  client.setDefaultOptions({ queries: { retry: false } });
  renderApp(
    <DocumentReview
      detail={caseDetail()}
      documentId={document.id}
      capabilities={{ ...CAPABILITIES, ...capabilities }}
      onClose={() => undefined}
    />,
    client,
  );
  await screen.findByRole("heading", { name: "Terms" });
  return {
    client,
    asked: () => calls.filter((call) => call.route === EXTRACT).length,
    breakReads: () => {
      broken = true;
    },
  };
}

const rate = () => screen.getByLabelText(/^Demurrage rate per day/);
const press = (name: string) => userEvent.click(screen.getByRole("button", { name }));
const question = () => screen.queryByRole("dialog", { name: "Replace what you typed?" });

async function retypeRate() {
  await userEvent.clear(rate());
  await userEvent.type(rate(), "21000");
}

async function citeAnother() {
  await userEvent.click(
    screen.getByRole("button", { name: /^Change ?evidence for Demurrage rate per day/ }),
  );
  await userEvent.click(await screen.findByRole("button", { name: /^Use p1\.5/ }));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("asking for a proposal", () => {
  it("keeps typed terms until the reviewer agrees to replace them", async () => {
    const { asked } = await open();
    await retypeRate();

    await press("Match known wording");
    expect(question()).toBeInTheDocument();
    await press("Keep my entries");
    expect(question()).not.toBeInTheDocument();
    expect(rate()).toHaveValue("21000");
    expect(asked()).toBe(0);

    await press("Match known wording");
    await press("Replace them");
    await vi.waitFor(() => {
      expect(rate()).toHaveValue("18000");
    });
    expect(asked()).toBe(1);
  });

  it("asks before a model replaces typed terms too", async () => {
    const { asked } = await open(DOCUMENT, { live_extraction: true, model_name: "a model" });
    await retypeRate();

    await press("Read with a model");

    expect(question()).toBeInTheDocument();
    expect(asked()).toBe(0);
  });

  it.each(["a reason", "a settled clause", "another citation"])(
    "counts %s as something typed",
    async (change) => {
      const { asked } = await open({
        ...DOCUMENT,
        flags: [
          {
            id: uuid(40),
            span_id: null,
            code: "time_exception",
            message: "Some time may be excluded.",
            origin: "pattern",
            state: "open",
            resolved_by: null,
            resolution: null,
          },
        ],
        spans: [span(), span({ id: uuid(21), ref: "p1.5", text: "Another paragraph.", y0: 0.5 })],
      });
      if (change === "a reason") {
        await userEvent.type(screen.getByLabelText("Comment (optional)"), "Checked.");
      } else if (change === "a settled clause") {
        await userEvent.type(screen.getByLabelText("Why this does not apply"), "No rain.");
      } else {
        await citeAnother();
      }

      await press("Match known wording");

      expect(question()).toBeInTheDocument();
      expect(asked()).toBe(0);
    },
  );

  it("does not ask when nothing was typed, or when it was typed back", async () => {
    const { asked } = await open();
    await retypeRate();
    await userEvent.clear(rate());
    await userEvent.type(rate(), "20000");

    await press("Match known wording");

    expect(question()).not.toBeInTheDocument();
    await vi.waitFor(() => {
      expect(rate()).toHaveValue("18000");
    });
    expect(asked()).toBe(1);
  });
});

describe("a value that its paragraph does not state", () => {
  const WARNING = /does not appear in the cited paragraph/;
  const proposed = (value_in_text: boolean) => ({
    ...DOCUMENT,
    approved: null,
    candidate: snapshot(
      { daily_rate: "18000.00", currency: "USD" },
      { evidence: { daily_rate: evidence({ value_in_text }), currency: evidence() } },
    ),
    spans: [span(), span({ id: uuid(21), ref: "p1.5", text: "The rate is USD 18,000.", y0: 0.5 })],
  });

  it("is pointed out before it is approved, under that field only", async () => {
    await open(proposed(false));

    expect(rate()).toHaveAccessibleDescription(WARNING);
    expect(screen.getAllByText(WARNING)).toHaveLength(1);
  });

  it("is not claimed when the paragraph states it", async () => {
    await open(proposed(true));

    expect(screen.queryByText(WARNING)).not.toBeInTheDocument();
  });

  it("is no longer claimed once the value was changed by hand", async () => {
    await open(proposed(false));

    await retypeRate();

    expect(screen.queryByText(WARNING)).not.toBeInTheDocument();
  });

  it("is no longer claimed once another paragraph was cited", async () => {
    await open(proposed(false));

    await citeAnother();

    expect(screen.queryByText(WARNING)).not.toBeInTheDocument();
  });
});

it("keeps the open document when a later read of it fails", async () => {
  const { client, breakReads } = await open();
  const reason = () =>
    within(screen.getByRole("region", { name: "Is this version in force?" })).getByLabelText(
      "Reason",
    );
  await userEvent.type(reason(), "Half typed");

  breakReads();
  await refetch(client);

  expect(client.getQueryState(["case", CASE_ID, "document", DOCUMENT.id])?.status).toBe("error");
  expect(reason()).toHaveValue("Half typed");
});
