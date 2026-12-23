import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { ErrorBoundary } from "./ErrorBoundary";

function Broken(): never {
  throw new RangeError("Invalid time value");
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it("replaces a failed page with a way out", () => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);

  render(
    <ErrorBoundary>
      <Broken />
    </ErrorBoundary>,
  );

  expect(screen.getByRole("alert")).toHaveTextContent("This page ran into a problem");
  expect(screen.getByRole("button", { name: "Reload" })).toBeInTheDocument();
});
