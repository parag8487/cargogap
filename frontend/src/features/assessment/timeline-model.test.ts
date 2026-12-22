import { describe, expect, it } from "vitest";

import type { Leg, Trace } from "../../api/schema";
import { buildTimeline } from "./timeline-model";

const at = (hours: number) => new Date(Date.UTC(2030, 0, 10) + hours * 3_600_000).toISOString();

function leg(role: "charter" | "sale", start: number, end = 216): Leg {
  const free = Math.min(start + 36, end);
  return {
    role,
    applicability: "applicable",
    nor_timing: null,
    delay_hours: String(start),
    clock_basis: "nor_delay",
    start_at: at(start),
    free_until: at(free),
    end_at: at(end),
    elapsed_hours: String(end - start),
    allowed_hours: "36",
    excess_hours: String(end - free),
    daily_rate: "20000",
    amount: "1.00",
    segments: [
      { kind: "waiting", start_at: at(0), end_at: at(start), hours: String(start) },
      { kind: "free", start_at: at(start), end_at: at(free), hours: String(free - start) },
      { kind: "chargeable", start_at: at(free), end_at: at(end), hours: String(end - free) },
    ],
  };
}

function trace(legs: Leg[], end: number | null = 216): Trace {
  return {
    legs,
    events: {
      nor_tendered: at(0),
      idd_start: at(-48),
      idd_end: at(-0.02),
      discharge_commenced: at(48),
      hoses_disconnected: end === null ? null : at(end),
    },
    explanation: [],
    limitations: [],
  };
}

describe("buildTimeline", () => {
  it("puts both agreements on one scale from NOR to disconnection", () => {
    const timeline = buildTimeline(trace([leg("charter", 6), leg("sale", 36)]));

    expect(timeline?.lanes.map((lane) => lane.role)).toEqual(["charter", "sale"]);
    const [waiting, free, chargeable] = timeline?.lanes[0]?.segments ?? [];
    expect(waiting?.left).toBe(0);
    expect(waiting?.width).toBeCloseTo((6 / 216) * 100);
    expect(free?.left).toBeCloseTo((6 / 216) * 100);
    expect((chargeable?.left ?? 0) + (chargeable?.width ?? 0)).toBeCloseTo(100);
  });

  it("measures the gap between the two clocks", () => {
    const gap = buildTimeline(trace([leg("charter", 6), leg("sale", 36)]))?.clockGap;

    expect(gap?.hours).toBe(30);
    expect(gap?.left).toBeCloseTo((6 / 216) * 100);
    expect(gap?.width).toBeCloseTo((30 / 216) * 100);
  });

  it("has no clock gap when both start together", () => {
    expect(buildTimeline(trace([leg("charter", 6), leg("sale", 6)]))?.clockGap).toBeNull();
  });

  it("places port events but not the discharge window, which has its own row in the records", () => {
    const events = buildTimeline(trace([leg("charter", 6)]))?.events ?? [];

    expect(events.map((event) => event.type)).toEqual([
      "nor_tendered",
      "discharge_commenced",
      "hoses_disconnected",
    ]);
    expect(events[2]?.left).toBe(100);
  });

  it.each([
    [216, 24],
    [50, 6],
    [20, 2],
    [1000, 120],
  ])("keeps ticks readable for a %d hour span", (span, step) => {
    const ticks = buildTimeline(trace([leg("charter", 2, span)], span))?.ticks ?? [];

    expect((ticks[1]?.hours ?? 0) - (ticks[0]?.hours ?? 0)).toBe(step);
    expect(ticks.length).toBeLessThanOrEqual(11);
  });

  it("is absent when an end point is missing", () => {
    expect(buildTimeline(trace([], null))).toBeNull();
  });
});
