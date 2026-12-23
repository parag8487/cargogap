/** Display formatting. Money stays a decimal string throughout and is never parsed to a float. */

export function formatAmount(amount: string): string {
  const negative = amount.startsWith("-");
  const [whole = "0", fraction = ""] = amount.replace("-", "").split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return `${negative ? "−" : ""}${grouped}.${fraction.padEnd(2, "0")}`;
}

export function formatRate(amount: string): string {
  return formatAmount(amount).replace(/\.00$/, "");
}

export function isZero(amount: string): boolean {
  return /^-?0*(\.0*)?$/.test(amount);
}

export function formatHours(hours: string | number): string {
  return `${Number(Number(hours).toFixed(2))} h`;
}

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;

export function hoursBetween(from: string, to: string): number {
  return (Date.parse(to) - Date.parse(from)) / HOUR;
}

/** To the nearest minute, because hours are shown to two decimals and events are kept in minutes. */
export function addHours(from: string, hours: number): string {
  return new Date(Date.parse(from) + Math.round(hours * 60) * MINUTE).toISOString();
}

/** Offset from notice of readiness, for example "T+48 h". */
export function formatOffset(nor: string, time: string): string {
  const minutes = Math.round(hoursBetween(nor, time) * 60);
  const whole = Math.floor(Math.abs(minutes) / 60);
  const rest = Math.abs(minutes) % 60;
  const parts = [whole > 0 || rest === 0 ? `${whole} h` : "", rest > 0 ? `${rest} min` : ""];
  return `T${minutes < 0 ? "−" : "+"}${parts.filter(Boolean).join(" ")}`;
}

const DATE = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
const TIME = new Intl.DateTimeFormat("en-GB", {
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "UTC",
});

export function formatDate(time: string): string {
  return DATE.format(new Date(time));
}

export function formatMoment(time: string): string {
  const date = new Date(time);
  return `${DATE.format(date)}, ${TIME.format(date)} UTC`;
}

/** An instant as "2030-01-10T12:00", to the minute, on a clock at this offset from UTC. */
export function toLocalTime(time: string, offset = "+00:00"): string {
  const ahead = Date.parse(`1970-01-01T00:00${offset}`);
  return new Date(Date.parse(time) - ahead).toISOString().slice(0, 16);
}

/**
 * Read a typed "2030-01-10 12:00". Native date inputs follow the browser's locale, where
 * 01/10/2030 can be January or October, so times are typed in one unambiguous order instead.
 */
export function parseLocalTime(text: string): string | null {
  const match = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})$/.exec(text.trim());
  if (!match) return null;
  const value = `${match[1] ?? ""}T${match[2] ?? ""}`;
  const parsed = new Date(`${value}Z`);
  return !Number.isNaN(parsed.getTime()) && toLocalTime(parsed.toISOString()) === value
    ? value
    : null;
}

export function formatBytes(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
