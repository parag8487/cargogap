import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it } from "vitest";

import type { ScenarioEvents } from "../../api/queries";
import type { EventSet } from "../../api/schema";
import { eventSet } from "../../test-tools";
import { ScenarioControls } from "./ScenarioControls";

function Scenario({ events = eventSet().events }: { events?: EventSet["events"] }) {
  const [scenario, setScenario] = useState<ScenarioEvents>({});
  return (
    <>
      <ScenarioControls events={events} scenario={scenario} onChange={setScenario} />
      <output>{JSON.stringify(scenario)}</output>
    </>
  );
}

const time = (label: string) => screen.getByLabelText(`${label}, date and time in UTC`);
const hours = (label: string) => screen.getByLabelText(`${label}, hours after NOR`);
const changes = () => JSON.parse(screen.getByRole("status").textContent) as ScenarioEvents;

const commencedAt = (occurred_at: string) =>
  eventSet().events.map((event) =>
    event.event === "discharge_commenced" ? { ...event, occurred_at } : event,
  );

afterEach(cleanup);

describe("ScenarioControls", () => {
  it("shows the offsets from the current NOR and moves nothing when they are passed", async () => {
    render(<Scenario />);
    expect(hours("Discharge commenced")).toHaveValue(48);

    await userEvent.clear(time("NOR tendered"));
    await userEvent.type(time("NOR tendered"), "2030-01-10 12:00{Enter}");
    expect(hours("Discharge commenced")).toHaveValue(36);

    await userEvent.click(hours("Discharge commenced"));
    await userEvent.tab();
    expect(changes()).toEqual({ nor_tendered: "2030-01-10T12:00Z" });
  });

  it.each(["{Tab}", "{Enter}", "0{Tab}"])(
    "leaves an event at an uneven time alone after %s",
    async (keys) => {
      render(<Scenario events={commencedAt("2030-01-10T05:20:00Z")} />);
      expect(hours("Discharge commenced")).toHaveValue(5.33);

      await userEvent.click(hours("Discharge commenced"));
      await userEvent.keyboard(keys);

      expect(changes()).toEqual({});
    },
  );

  it("takes typed hours to the nearest minute, so that the box keeps what was typed", async () => {
    render(<Scenario />);

    await userEvent.clear(hours("Discharge commenced"));
    await userEvent.type(hours("Discharge commenced"), "5.33{Enter}");

    expect(changes()).toEqual({ discharge_commenced: "2030-01-10T05:20Z" });
    expect(hours("Discharge commenced")).toHaveValue(5.33);
  });

  it("keeps keyboard focus on Enter", async () => {
    render(<Scenario />);

    await userEvent.clear(hours("Discharge commenced"));
    await userEvent.type(hours("Discharge commenced"), "12{Enter}");

    expect(changes()).toEqual({ discharge_commenced: "2030-01-10T12:00Z" });
    expect(hours("Discharge commenced")).toHaveFocus();
  });

  it("puts a removed event back when hours are typed", async () => {
    render(<Scenario />);
    await userEvent.click(screen.getByRole("button", { name: /^Remove ?Discharge commenced/ }));
    expect(hours("Discharge commenced")).toHaveValue(null);

    await userEvent.type(hours("Discharge commenced"), "0{Enter}");

    expect(changes()).toEqual({ discharge_commenced: "2030-01-10T00:00Z" });
  });
});
