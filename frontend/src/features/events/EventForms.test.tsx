import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useCase } from "../../api/queries";
import type { CaseDetail } from "../../api/schema";
import {
  CASE_ID,
  caseDetail,
  eventSet,
  refetch,
  refusal,
  renderApp,
  serve,
} from "../../test-tools";
import { ConfirmEventsForm, ManualEventsForm } from "./EventForms";

const CASE = `GET /cases/${CASE_ID}`;
const RECORD = `POST /cases/${CASE_ID}/events`;
const CONFIRM = `POST /cases/${CASE_ID}/events/${eventSet().id}/confirm`;

const box = (label: string) => screen.getByLabelText<HTMLInputElement>(label);
const offset = () => screen.getByLabelText<HTMLSelectElement>("Times are in");

/** The form as the page shows it, on whatever the case is now. */
function Correction({ onDone = () => undefined }: { onDone?: () => void }) {
  const detail = useCase(CASE_ID);
  return detail.data ? <ManualEventsForm detail={detail.data} onDone={onDone} /> : null;
}

function Confirmation() {
  const detail = useCase(CASE_ID).data;
  const proposed = detail?.events.proposed;
  return proposed ? (
    <ConfirmEventsForm detail={detail} proposed={proposed} readOnly={false} />
  ) : null;
}

const withConfirmed = (changes: Partial<CaseDetail> = {}) =>
  caseDetail({ events: { confirmed: eventSet(), proposed: null, history: [] }, ...changes });

async function openCorrection(detail = withConfirmed()) {
  const calls = serve({ [CASE]: () => ({ json: detail }), [RECORD]: () => ({ json: eventSet() }) });
  renderApp(<Correction />);
  await screen.findByLabelText("Times are in");
  return calls;
}

async function save(button = "Save as a new version") {
  if (!screen.getByLabelText<HTMLTextAreaElement>("Basis").value) {
    await userEvent.type(screen.getByLabelText("Basis"), "Checked.");
  }
  await userEvent.click(screen.getByRole("button", { name: button }));
}

const sent = (calls: { route: string; body: unknown }[], route: string) =>
  calls.filter((call) => call.route === route).map((call) => call.body as Record<string, unknown>);

function instants(body: Record<string, unknown> | undefined) {
  return Object.fromEntries(
    Object.entries(body?.["events"] as Record<string, string>).map(([type, time]) => [
      type,
      new Date(time).toISOString(),
    ]),
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("ManualEventsForm", () => {
  it("rewrites the shown times for another offset and keeps every instant", async () => {
    const calls = await openCorrection();

    await userEvent.selectOptions(offset(), "+04:00");
    expect(box("NOR tendered")).toHaveValue("2030-01-10 04:00");
    await userEvent.clear(box("Discharge commenced"));
    await userEvent.type(box("Discharge commenced"), "2030-01-12 05:00");
    await save();

    expect(instants(sent(calls, RECORD)[0])).toEqual({
      nor_tendered: "2030-01-10T00:00:00.000Z",
      discharge_commenced: "2030-01-12T01:00:00.000Z",
      hoses_disconnected: "2030-01-19T00:00:00.000Z",
    });
  });

  it("asks for the offset before the times and says that changing it moves nothing", async () => {
    await openCorrection();

    expect(offset().compareDocumentPosition(box("IDD window opens"))).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );
    expect(offset()).toHaveAccessibleDescription(/rewrites the times below/);
  });

  it.each([
    ["+05:30", "2030-01-10 05:30"],
    ["+05:45", "2030-01-10 05:45"],
    ["+03:30", "2030-01-10 03:30"],
    ["-09:30", "2030-01-09 14:30"],
    ["-03:30", "2030-01-09 20:30"],
  ])("offers UTC%s", async (value, shown) => {
    const calls = await openCorrection();

    await userEvent.selectOptions(offset(), value);
    expect(box("NOR tendered")).toHaveValue(shown);
    await save();

    expect(instants(sent(calls, RECORD)[0])).toMatchObject({
      nor_tendered: "2030-01-10T00:00:00.000Z",
    });
  });

  it("lists the offsets from west to east without repeats", async () => {
    await openCorrection();

    const minutes = [...offset().options].map(
      (option) => 0 - Date.parse(`1970-01-01T00:00${option.value}`) / 60_000,
    );
    expect(minutes).toEqual([...new Set(minutes)].sort((a, b) => a - b));
  });

  it("keeps the seconds of an event that nobody touched", async () => {
    const [nor, ...others] = eventSet().events;
    if (!nor) throw new Error("no events");
    const events = [{ ...nor, occurred_at: "2030-01-10T00:00:30Z" }, ...others];
    const calls = await openCorrection(
      caseDetail({ events: { confirmed: eventSet({ events }), proposed: null, history: [] } }),
    );

    await userEvent.selectOptions(offset(), "+05:30");
    await save();

    expect(instants(sent(calls, RECORD)[0])).toMatchObject({
      nor_tendered: "2030-01-10T00:00:30.000Z",
    });
  });

  it("keeps the cargo and port of the set it corrects", async () => {
    const other = eventSet({ cargo_ref: "CG-002", discharge_port: "Port Aldous" });
    const calls = await openCorrection(
      caseDetail({ events: { confirmed: other, proposed: null, history: [] } }),
    );

    await save();

    expect(sent(calls, RECORD)[0]).toMatchObject({
      cargo_ref: "CG-002",
      discharge_port: "Port Aldous",
    });
  });

  it("uses the case's own cargo and port when there is nothing to correct", async () => {
    const calls = await openCorrection(caseDetail());

    await userEvent.type(box("NOR tendered"), "2030-01-10 00:00");
    await save();

    expect(sent(calls, RECORD)[0]).toMatchObject({
      cargo_ref: "CG-001",
      discharge_port: "Port Meridian",
    });
  });

  it("does not overwrite a change it was opened before, until the person has been told", async () => {
    let current = withConfirmed({ revision: 5 });
    const onDone = vi.fn();
    const calls = serve({
      [CASE]: () => ({ json: current }),
      [RECORD]: (body) =>
        (body as { expected_revision: number }).expected_revision === current.revision
          ? { json: eventSet() }
          : refusal(409, "This case changed since you opened it."),
    });
    const { client } = renderApp(<Correction onDone={onDone} />);
    await screen.findByLabelText("Times are in");
    await userEvent.type(screen.getByLabelText("Basis"), "Checked.");

    current = withConfirmed({ revision: 7 });
    await refetch(client);
    await save();

    expect(await screen.findByRole("alert")).toHaveTextContent("This case changed");
    expect(screen.getByLabelText("Basis")).toHaveValue("Checked.");
    expect(onDone).not.toHaveBeenCalled();

    await save();
    await vi.waitFor(() => {
      expect(onDone).toHaveBeenCalled();
    });
    expect(sent(calls, RECORD).map((body) => body["expected_revision"])).toEqual([5, 7]);
  });
});

describe("ConfirmEventsForm", () => {
  it("does not confirm over a change it was opened before, until the person has been told", async () => {
    const proposed = eventSet({ state: "proposed" });
    const at = (revision: number) =>
      caseDetail({ revision, events: { confirmed: null, proposed, history: [] } });
    let current = at(5);
    const calls = serve({
      [CASE]: () => ({ json: current }),
      [CONFIRM]: (body) =>
        (body as { expected_revision: number }).expected_revision === current.revision
          ? { json: eventSet() }
          : refusal(409, "This case changed since you opened it."),
    });
    const { client } = renderApp(<Confirmation />);
    await screen.findByLabelText("Basis");

    current = at(6);
    await refetch(client);
    await save("Confirm events");
    expect(await screen.findByRole("alert")).toHaveTextContent("This case changed");
    expect(screen.getByLabelText("Basis")).toHaveValue("Checked.");

    await save("Confirm events");
    await vi.waitFor(() => {
      expect(sent(calls, CONFIRM).map((body) => body["expected_revision"])).toEqual([5, 6]);
    });
  });
});
