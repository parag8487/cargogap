import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { eventSet } from "../../test-tools";
import { TryList } from "./TryList";

afterEach(() => {
  cleanup();
  localStorage.clear();
});

it("changes one event for the visitor", async () => {
  const onScenario = vi.fn();
  render(<TryList events={eventSet().events} onScenario={onScenario} onAmendment={null} />);

  await userEvent.click(screen.getByRole("button", { name: /Unload sooner/ }));
  expect(onScenario).toHaveBeenLastCalledWith({ discharge_commenced: "2030-01-10T12:00Z" });

  await userEvent.click(screen.getByRole("button", { name: "Remove the finish time" }));
  expect(onScenario).toHaveBeenLastCalledWith({ hoses_disconnected: null });
  expect(screen.queryByRole("button", { name: /signed amendment/ })).not.toBeInTheDocument();
});

it("stays hidden once a visitor has hidden it", async () => {
  const list = <TryList events={eventSet().events} onScenario={vi.fn()} onAmendment={vi.fn()} />;
  render(list);
  expect(screen.getByRole("button", { name: /signed amendment/ })).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "Hide" }));
  expect(screen.queryByRole("button", { name: /signed amendment/ })).not.toBeInTheDocument();

  cleanup();
  render(list);
  expect(screen.queryByRole("button", { name: /signed amendment/ })).not.toBeInTheDocument();
});
