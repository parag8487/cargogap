import { cleanup, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useCase } from "../../api/queries";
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

    await press("Ask the reader agent");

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

describe("a change made elsewhere", () => {
  const CASE = `GET /cases/${CASE_ID}`;
  const TERMS = `POST /cases/${CASE_ID}/terms/review`;
  const VERSION = `POST /cases/${CASE_ID}/documents/${DOCUMENT.id}/review`;

  function Page() {
    const detail = useCase(CASE_ID).data;
    if (!detail) return null;
    return (
      <DocumentReview
        detail={detail}
        documentId={DOCUMENT.id}
        capabilities={CAPABILITIES}
        onClose={() => undefined}
      />
    );
  }

  /** A server that checks revisions the way the real one does. */
  async function start() {
    let revision = 5;
    const checked = (body: unknown, json: unknown) => {
      const sent = body as { expected_revision: number };
      if (sent.expected_revision !== revision) {
        return refusal(409, "This case changed since you opened it.");
      }
      revision += 1;
      return { json };
    };
    const calls = serve({
      [CASE]: () => ({ json: caseDetail({ revision }) }),
      [READ]: () => ({ json: DOCUMENT }),
      [`${READ}/pages/1`]: () => ({ json: "image" }),
      [TERMS]: (body) => checked(body, { id: uuid(90) }),
      [VERSION]: (body) => checked(body, DOCUMENT),
    });
    const view = renderApp(<Page />);
    await screen.findByRole("heading", { name: "Terms" });
    return {
      ...view,
      somebodyElseSaves: async () => {
        revision += 1;
        await refetch(view.client);
      },
      revisionsSent: (route: string) =>
        calls
          .filter((call) => call.route === route)
          .map((call) => (call.body as { expected_revision: number }).expected_revision),
    };
  }

  const terms = () => within(screen.getByRole("form", { name: "Terms" }));
  const version = () => within(screen.getByRole("region", { name: "Is this version in force?" }));
  const approve = () => userEvent.click(terms().getByRole("button", { name: /^Approve/ }));

  it("is mentioned before terms are approved over it", async () => {
    const server = await start();
    await retypeRate();
    await userEvent.type(terms().getByRole("textbox", { name: /^Reason/ }), "Misread.");

    await server.somebodyElseSaves();
    await approve();
    expect(await screen.findByRole("alert")).toHaveTextContent("This case changed");
    expect(rate()).toHaveValue("21000");

    await approve();
    expect(server.revisionsSent(TERMS)).toEqual([5, 6]);
  });

  it("is still mentioned after the document was left and opened again", async () => {
    const server = await start();
    await retypeRate();
    await userEvent.type(terms().getByRole("textbox", { name: /^Reason/ }), "Misread.");
    server.unmount();

    await server.somebodyElseSaves();
    renderApp(<Page />, server.client);
    await screen.findByRole("heading", { name: "Terms" });
    await approve();

    expect(await screen.findByRole("alert")).toHaveTextContent("This case changed");
    expect(server.revisionsSent(TERMS)).toEqual([5]);
  });

  it("does not matter to a form that was left without typing", async () => {
    const server = await start();
    server.unmount();

    await server.somebodyElseSaves();
    renderApp(<Page />, server.client);
    await screen.findByRole("heading", { name: "Terms" });
    await retypeRate();
    await userEvent.type(terms().getByRole("textbox", { name: /^Reason/ }), "Misread.");
    await approve();

    expect(server.revisionsSent(TERMS)).toEqual([6]);
  });

  it("is mentioned before a version is rejected over it", async () => {
    const server = await start();
    await userEvent.type(version().getByRole("textbox", { name: /^Reason/ }), "Superseded.");
    const reject = () => userEvent.click(version().getByRole("button", { name: /^Reject/ }));

    await server.somebodyElseSaves();
    await reject();
    expect(await version().findByRole("alert")).toHaveTextContent("This case changed");

    await reject();
    expect(server.revisionsSent(VERSION)).toEqual([5, 6]);
  });
});

describe("the next step", () => {
  const proposed = snapshot({ daily_rate: "18000.00" }, { id: uuid(31) });
  it.each([
    ["to propose terms", { approved: null }, "propose the terms"],
    ["to check a proposal", { candidate: proposed }, "compare the proposed terms with the page"],
    ["to decide on the version", {}, "whether this version is in force"],
    ["to go back", { status: "accepted" }, "go back to the case"],
    ["that a draft cannot count", { declared_status: "draft" }, "cannot be accepted"],
  ] satisfies [string, Partial<DocumentDetail>, string][])("is %s", async (_, changes, words) => {
    await open({ ...DOCUMENT, ...changes });

    expect(screen.getByText("Next:").parentElement).toHaveTextContent(words);
  });

  it("is not shown where nothing can be changed", async () => {
    await open(DOCUMENT, { read_only: true });

    expect(screen.queryByText("Next:")).not.toBeInTheDocument();
  });
});
