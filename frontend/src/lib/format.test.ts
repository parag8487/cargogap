import { describe, expect, it } from "vitest";

import {
  addHours,
  formatAmount,
  formatHours,
  formatMoment,
  formatOffset,
  formatRate,
  isZero,
  parseLocalTime,
  toLocalTime,
} from "./format";

const NOR = "2030-01-10T00:00:00Z";

describe("money", () => {
  it.each([
    ["145000.00", "145,000.00"],
    ["0.00", "0.00"],
    ["-35000.00", "−35,000.00"],
    ["6666.67", "6,666.67"],
    ["12345678901234.56", "12,345,678,901,234.56"],
    ["999", "999.00"],
  ])("formats %s without rounding", (input, expected) => {
    expect(formatAmount(input)).toBe(expected);
  });

  it("drops empty cents from a rate but keeps real ones", () => {
    expect(formatRate("20000.00")).toBe("20,000");
    expect(formatRate("20000.50")).toBe("20,000.50");
  });

  it.each([
    ["0.00", true],
    ["0", true],
    ["0.01", false],
    ["100.00", false],
  ])("knows whether %s is zero", (input, expected) => {
    expect(isZero(input)).toBe(expected);
  });
});

describe("parseLocalTime", () => {
  it.each([
    ["2030-01-10 12:00", "2030-01-10T12:00"],
    [" 2030-01-10T00:05 ", "2030-01-10T00:05"],
  ])("reads %s", (text, expected) => {
    expect(parseLocalTime(text)).toBe(expected);
  });

  it.each(["01/10/2030 12:00", "2030-02-30 00:00", "2030-01-10 24:00", "2030-01-10", "soon", ""])(
    "refuses %s rather than guessing",
    (text) => {
      expect(parseLocalTime(text)).toBeNull();
    },
  );
});

describe("time", () => {
  it("shows offsets from NOR on both sides", () => {
    expect(formatOffset(NOR, "2030-01-12T00:00:00Z")).toBe("T+48 h");
    expect(formatOffset(NOR, "2030-01-09T23:00:00Z")).toBe("T−1 h");
    expect(formatOffset(NOR, "2030-01-10T00:20:00Z")).toBe("T+20 min");
    expect(formatOffset(NOR, "2030-01-09T23:59:00Z")).toBe("T−1 min");
    expect(formatOffset(NOR, "2030-01-10T12:30:00Z")).toBe("T+12 h 30 min");
    expect(formatOffset(NOR, NOR)).toBe("T+0 h");
  });

  it("formats UTC whatever the browser's timezone", () => {
    expect(formatMoment("2030-01-10T04:00:00+04:00")).toBe("10 Jan 2030, 00:00 UTC");
  });

  it.each([
    ["+00:00", "2030-01-10T00:00"],
    ["+05:45", "2030-01-10T05:45"],
    ["-09:30", "2030-01-09T14:30"],
  ])("reads an instant on a clock at %s", (offset, expected) => {
    expect(toLocalTime(NOR, offset)).toBe(expected);
  });

  it("adds hours to the nearest minute and trims decimals", () => {
    expect(addHours(NOR, 12)).toBe("2030-01-10T12:00:00.000Z");
    expect(addHours(NOR, 5.33)).toBe("2030-01-10T05:20:00.000Z");
    expect(addHours(NOR, -0.33)).toBe("2030-01-09T23:40:00.000Z");
    expect(formatHours("36.00")).toBe("36 h");
    expect(formatHours("8.3333333333")).toBe("8.33 h");
  });
});
