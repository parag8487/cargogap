import type { QueryClient } from "@tanstack/react-query";
import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { createQueryClient } from "./api/query-client";
import { App } from "./App";
import { CAPABILITIES, refetch, refusal, renderApp, serve } from "./test-tools";

/** Failures show at once here. When a read is repeated is tested with the query client. */
function withoutRetries(): QueryClient {
  const client = createQueryClient();
  client.setDefaultOptions({ queries: { retry: false } });
  return client;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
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
      await userEvent.click(await screen.findByRole("button", { name: "New case" }));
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

    expect(await screen.findByRole("heading", { name: "No cargo cases yet" })).toBeInTheDocument();
  });

  it("still asks for a token when the server stops accepting the session", async () => {
    let expired = false;
    serve({
      "GET /cases": () => (expired ? refusal(401, "Sign in.") : { json: [] }),
      "GET /capabilities": () => ({ json: CAPABILITIES }),
    });
    const { client } = renderApp(<App />, withoutRetries());
    await screen.findByRole("heading", { name: "No cargo cases yet" });

    expired = true;
    await refetch(client);

    expect(await screen.findByLabelText("Access token")).toBeInTheDocument();
  });
});
