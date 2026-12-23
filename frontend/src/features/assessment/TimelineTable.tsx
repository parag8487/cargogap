import type { Leg, Trace } from "../../api/schema";
import {
  formatAmount,
  formatHours,
  formatMoment,
  formatOffset,
  formatRate,
} from "../../lib/format";
import { ROLE_LABELS } from "../../lib/labels";

/** The same trace as rows, for reading precisely, by keyboard or with a screen reader. */
export function TimelineTable({ trace }: { trace: Trace }) {
  const nor = trace.events.nor_tendered;
  if (!nor) return null;
  const legs = trace.legs.filter((leg) => leg.applicability === "applicable");
  const moment = (time: string | null) =>
    time ? `${formatMoment(time)} (${formatOffset(nor, time)})` : "";

  const rows: { label: string; value: (leg: Leg) => string }[] = [
    { label: "Clock starts", value: (leg) => moment(leg.start_at) },
    {
      label: "Started by",
      value: (leg) =>
        leg.clock_basis === "discharge_commenced"
          ? "Discharge commencing"
          : `NOR + ${formatHours(leg.delay_hours ?? "0")}${leg.nor_timing === "late" ? ", late NOR" : ""}`,
    },
    { label: "Allowed time ends", value: (leg) => moment(leg.free_until) },
    { label: "Hoses disconnected", value: (leg) => moment(leg.end_at) },
    { label: "Time counted", value: (leg) => formatHours(leg.elapsed_hours ?? "0") },
    { label: "Allowed time", value: (leg) => formatHours(leg.allowed_hours ?? "0") },
    { label: "Chargeable time", value: (leg) => formatHours(leg.excess_hours ?? "0") },
    { label: "Rate", value: (leg) => `USD ${formatRate(leg.daily_rate ?? "0")} per 24 h` },
    { label: "Amount", value: (leg) => `USD ${formatAmount(leg.amount ?? "0")}` },
  ];

  return (
    <div className="relative overflow-x-auto">
      <table className="w-full text-sm sm:min-w-xl">
        <caption className="sr-only">How each amount is calculated</caption>
        <thead>
          <tr className="border-b border-line-strong text-left">
            <th scope="col" className="w-44 py-1.5 max-sm:w-24 pr-3 font-medium text-ink-2">
              Step
            </th>
            {legs.map((leg) => (
              <th key={leg.role} scope="col" className="py-1.5 pr-3 font-medium">
                {ROLE_LABELS[leg.role]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.label} className="border-b border-line last:font-medium">
              <th scope="row" className="py-1.5 pr-3 text-left font-normal text-ink-2">
                {row.label}
              </th>
              {legs.map((leg) => (
                <td key={leg.role} className="py-1.5 pr-3">
                  {row.value(leg)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
