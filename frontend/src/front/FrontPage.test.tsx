import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { FrontPage } from "./FrontPage";

const SAMPLE = "https://cargogap-production.up.railway.app/?view=about&open=sample";
const awake = () => Promise.resolve(new Response("{}"));
const starting = () => Promise.reject(new TypeError("Failed to fetch"));

const button = () => screen.getByRole("button", { name: "Open the sample case" });
const press = () => {
  act(() => {
    button().click();
  });
};
const wait = (seconds: number) => act(() => vi.advanceTimersByTimeAsync(seconds * 1000));

function show(server: () => Promise<Response>) {
  const leave = vi.fn();
  const fetch = vi.fn(server);
  vi.stubGlobal("fetch", fetch);
  render(<FrontPage leave={leave} />);
  return { leave, fetch };
}

beforeEach(() => {
  vi.useFakeTimers();
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("wakes the demo while the visitor reads, and opens it at once when it is awake", async () => {
  const { leave, fetch } = show(awake);
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Who pays when an oil");
  await wait(0);

  expect(fetch).toHaveBeenCalledOnce();
  expect(screen.getByRole("status")).toHaveTextContent("The demo is awake.");
  expect(leave).not.toHaveBeenCalled();
  press();
  expect(leave).toHaveBeenCalledExactlyOnceWith(SAMPLE);
});

it("keeps an early click and opens the demo as soon as it answers", async () => {
  let up = false;
  const { leave } = show(() => (up ? awake() : starting()));
  await wait(3);
  press();
  expect(button()).toHaveAttribute("aria-busy", "true");
  expect(screen.getByRole("status")).toHaveTextContent("It opens by itself");
  expect(leave).not.toHaveBeenCalled();

  up = true;
  await wait(2);
  expect(leave).toHaveBeenCalledExactlyOnceWith(SAMPLE);
  expect(button()).toHaveAttribute("aria-busy", "false");
});

it("does not take the error page of a starting server for an answer", async () => {
  const { leave } = show(() => Promise.resolve(new Response("", { status: 502 })));
  press();
  await wait(10);

  expect(leave).not.toHaveBeenCalled();
});

it("says so when the demo stays silent, and tries again when asked", async () => {
  let up = false;
  const { leave } = show(() => (up ? awake() : starting()));
  press();
  await wait(100);
  expect(screen.getByRole("status")).toHaveTextContent("does not answer");
  expect(button()).toHaveAttribute("aria-busy", "false");

  up = true;
  press();
  await wait(0);
  expect(leave).toHaveBeenCalledOnce();
});

it("asks again when the demo may have fallen asleep during a long read", async () => {
  let up = true;
  const { leave } = show(() => (up ? awake() : starting()));
  await wait(0);
  up = false;
  await wait(9 * 60);

  press();
  await wait(1);
  expect(leave).not.toHaveBeenCalled();
  expect(button()).toHaveAttribute("aria-busy", "true");
});
