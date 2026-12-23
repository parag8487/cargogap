import { cleanup, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import type { Capabilities } from "../../api/schema";
import { CAPABILITIES, renderApp } from "../../test-tools";
import { StartScreen } from "./StartScreen";

const open = (changes: Partial<Capabilities> = {}) =>
  renderApp(
    <StartScreen
      capabilities={{ ...CAPABILITIES, ...changes }}
      onOpen={() => undefined}
      onSample={() => undefined}
    />,
  );

afterEach(cleanup);

it("says what the project is for and links to its source", () => {
  open();

  expect(
    screen.getByRole("heading", { level: 1, name: "Who pays when an oil tanker waits?" }),
  ).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Source code/ })).toHaveAttribute(
    "href",
    "https://github.com/parag8487/cargogap",
  );
});

it("says which parts are AI agents, and names the model behind them", () => {
  open({ live_extraction: true, model_name: "some-model" });

  const roles = screen.getByRole("list", { name: "Who does what" });
  expect(roles).toHaveTextContent("The reader agent, on some-model,");
  expect(roles).toHaveTextContent("The explainer agent");
});

it("does not claim an agent that is switched off", () => {
  open();

  expect(screen.getByRole("list", { name: "Who does what" })).toHaveTextContent(
    "The reader agent is switched off on this server",
  );
});

it("offers nothing that a read-only server refuses", () => {
  open({ read_only: true });

  expect(screen.queryByRole("button", { name: "Open the sample case" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Start an empty case" })).not.toBeInTheDocument();
});
