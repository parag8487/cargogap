import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { Tour, type TourStep } from "./Tour";

const show = vi.fn();
const STEPS: TourStep[] = [
  { target: "one", title: "First", text: "About the first part." },
  { target: "two", title: "Second", text: "About the second part.", show },
  { target: "gone", title: "Third", text: "This part is not on the page." },
];

function start(onClose = vi.fn()) {
  render(
    <>
      <p data-tour="one">One</p>
      <p data-tour="two">Two</p>
      <Tour steps={STEPS} onClose={onClose} />
    </>,
  );
  return onClose;
}

afterEach(() => {
  cleanup();
  show.mockClear();
});

it("walks through the steps and back, and ends after the last one", async () => {
  const onClose = start();
  expect(screen.getByRole("dialog", { name: "First" })).toHaveTextContent("1 of 3");
  expect(screen.queryByRole("button", { name: "Back" })).not.toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(screen.getByRole("dialog", { name: "Second" })).toHaveTextContent(
    "About the second part.",
  );
  expect(show).toHaveBeenCalledOnce();

  await userEvent.click(screen.getByRole("button", { name: "Back" }));
  expect(screen.getByRole("dialog", { name: "First" })).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(screen.getByRole("dialog", { name: "Third" })).toBeInTheDocument();
  expect(onClose).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Finish" }));
  expect(onClose).toHaveBeenCalledOnce();
});

it("can be skipped at any step, with the button or with Escape", async () => {
  const onClose = start();
  await userEvent.click(screen.getByRole("button", { name: "Skip tour" }));
  expect(onClose).toHaveBeenCalledOnce();

  fireEvent(screen.getByRole("dialog"), new Event("cancel", { cancelable: true }));
  expect(onClose).toHaveBeenCalledTimes(2);
});

it("follows the arrow keys", async () => {
  start();

  await userEvent.keyboard("{ArrowRight}");
  expect(screen.getByRole("dialog", { name: "Second" })).toBeInTheDocument();
  await userEvent.keyboard("{ArrowLeft}");
  expect(screen.getByRole("dialog", { name: "First" })).toBeInTheDocument();
});
