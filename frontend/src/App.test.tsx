import type { QueryClient } from "@tanstack/react-query";
import { act, cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { createQueryClient } from "./api/query-client";
import { App } from "./App";
import {
  CAPABILITIES,
  CASE_ID,
  assessment,
  caseDetail,
  refetch,
  refusal,
  renderApp,
  serve,
} from "./test-tools";

/** Failures show at once here. When a read is repeated is tested with the query client. */
function withoutRetries(): QueryClient {
  const client = createQueryClient();
  client.setDefaultOptions({ queries: { retry: false } });
  return client;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
  window.history.replaceState(null, "", "/");
});

describe("App", () => {
  it.each(["GET /cases", "GET /capabilities"])(
    "keeps the page and what was typed when a later %s fails",
    async (failing) => {
      let broken = false;
      const answer = (route: string, json: unknown) => () =>
        broken && route === failing ? refusal(500, "Something went wrong.") : { json };
      serve({
        "GET /cases": answer("GET /cases", []),
        "GET /capabilities": answer("GET /capabilities", CAPABILITIES),
      });
      const { client } = renderApp(<App />, withoutRetries());
      await userEvent.click(await screen.findByRole("button", { name: "Start an empty case" }));
      await userEvent.type(screen.getByLabelText("Case name"), "Half typed");

      broken = true;
      await refetch(client);

      expect(client.getQueryState([failing.replace("GET /", "")])?.status).toBe("error");
      expect(screen.getByLabelText("Case name")).toHaveValue("Half typed");
      expect(screen.queryByText("Something went wrong.")).not.toBeInTheDocument();
    },
  );

  it("shows the whole-page error and a way to retry when nothing was loaded", async () => {
    let broken = true;
    serve({
      "GET /cases": () => (broken ? refusal(500, "Something went wrong.") : { json: [] }),
      "GET /capabilities": () => ({ json: CAPABILITIES }),
    });
    renderApp(<App />, withoutRetries());
    expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong.");

    broken = false;
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));

    expect(
      await screen.findByRole("heading", { name: "Who pays when an oil tanker waits?" }),
    ).toBeInTheDocument();
  });

  it("still asks for a token when the server stops accepting the session", async () => {
    let expired = false;
    serve({
      "GET /cases": () => (expired ? refusal(401, "Sign in.") : { json: [] }),
      "GET /capabilities": () => ({ json: CAPABILITIES }),
    });
    const { client } = renderApp(<App />, withoutRetries());
    await screen.findByRole("heading", { name: "Who pays when an oil tanker waits?" });

    expired = true;
    await refetch(client);

    expect(await screen.findByLabelText("Access token")).toBeInTheDocument();
  });

  it("starts the tour for a first visitor, not again, and offers it from every case", async () => {
    const sample = caseDetail({ mode: "sample", assessment: assessment() });
    const { agreements, events, readiness, assessment: result, decisions, ...summary } = sample;
    expect([agreements, events, readiness, result, decisions]).toBeDefined();
    let loaded = false;
    serve({
      "GET /cases": () => ({ json: loaded ? [summary] : [] }),
      "GET /capabilities": () => ({ json: CAPABILITIES }),
      [`GET /cases/${CASE_ID}`]: () => ({ json: sample }),
      "POST /samples/golden?fresh=false": () => {
        loaded = true;
        return { json: summary };
      },
    });
    renderApp(<App />, withoutRetries());

    await userEvent.click(await screen.findByRole("button", { name: "Open the sample case" }));
    await userEvent.click(await screen.findByRole("button", { name: "Skip tour" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "About" }));
    await userEvent.click(await screen.findByRole("button", { name: "Open the sample case" }));
    await screen.findByRole("heading", { name: "When each clock runs" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Tour" }));
    expect(screen.getByRole("button", { name: "Skip tour" })).toBeInTheDocument();
  });

  it("opens the sample for a visitor who comes from the front page, but only once", async () => {
    const sample = caseDetail({ mode: "sample", assessment: assessment() });
    const { agreements, events, readiness, assessment: result, decisions, ...summary } = sample;
    expect([agreements, events, readiness, result, decisions]).toBeDefined();
    const calls = serve({
      "GET /cases": () => ({ json: [] }),
      "GET /capabilities": () => ({ json: CAPABILITIES }),
      [`GET /cases/${CASE_ID}`]: () => ({ json: sample }),
      "POST /samples/golden?fresh=false": () => ({ json: summary }),
    });
    window.history.replaceState(null, "", "/?view=about&open=sample");
    renderApp(<App />, withoutRetries());

    expect(await screen.findByRole("button", { name: "Skip tour" })).toBeInTheDocument();
    expect(window.location.search).toBe(`?case=${CASE_ID}`);
    expect(calls.filter((call) => call.route.startsWith("POST"))).toHaveLength(1);

    // Going back shows the introduction. It must not send the visitor forward again.
    act(() => {
      window.history.back();
    });
    expect(await screen.findByRole("button", { name: "Open the sample case" })).toBeEnabled();
    expect(calls.filter((call) => call.route.startsWith("POST"))).toHaveLength(1);
  });
});
