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

const HOUR = 3_600_000;

export function hoursBetween(from: string, to: string): number {
  return (Date.parse(to) - Date.parse(from)) / HOUR;
}

export function addHours(from: string, hours: number): string {
  return new Date(Date.parse(from) + hours * HOUR).toISOString();
}

/** Offset from notice of readiness, for example "T+48 h". */
export function formatOffset(nor: string, time: string): string {
  const hours = Number(hoursBetween(nor, time).toFixed(2));
  return `T${hours < 0 ? "−" : "+"}${Math.abs(hours)} h`;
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

/** Value for a datetime-local input that the interface labels as UTC. */
export function toInputTime(time: string): string {
  return new Date(time).toISOString().slice(0, 16);
}

export function fromInputTime(value: string): string {
  return `${value}Z`;
}

export function formatBytes(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
