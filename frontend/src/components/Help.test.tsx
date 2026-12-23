import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import { Help } from "./Help";

afterEach(cleanup);

it("ties a named button to the explanation it opens", () => {
  render(<Help topic="time" />);

  const button = screen.getByRole("button", { name: "What is this: Allowed time" });
  const explanation = document.getElementById(button.getAttribute("popovertarget") ?? "");

  expect(explanation).toHaveAttribute("popover", "auto");
  expect(explanation).toHaveTextContent("The free hours for unloading.");
});
