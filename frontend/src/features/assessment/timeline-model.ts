/** Turn an engine trace into positions on one shared time scale, as percentages of its width. */

import type { EventType, Segment, Trace } from "../../api/schema";
import { hoursBetween } from "../../lib/format";

export interface Placed {
  left: number;
  width: number;
}

export interface TimelineSegment extends Placed {
  source: Segment;
}

export interface Lane {
  role: "charter" | "sale";
  segments: TimelineSegment[];
}

export interface EventMark {
  type: EventType;
  time: string;
  left: number;
}

export interface Tick {
  hours: number;
  left: number;
}

export interface TimelineModel {
  nor: string;
  spanHours: number;
  lanes: Lane[];
  events: EventMark[];
  ticks: Tick[];
  /** The stretch where one agreement's clock is running and the other's is not. */
  clockGap: (Placed & { hours: number; later: "charter" | "sale" }) | null;
}

const EVENTS: EventType[] = ["nor_tendered", "discharge_commenced", "hoses_disconnected"];
const STEPS = [1, 2, 6, 12, 24, 48, 72, 120, 240, 480];
const MAX_TICKS = 11;

export function buildTimeline(trace: Trace): TimelineModel | null {
  const nor = trace.events.nor_tendered;
  const end = trace.events.hoses_disconnected;
  if (!nor || !end) return null;
  const spanHours = hoursBetween(nor, end);
  if (spanHours <= 0) return null;

  const position = (time: string) => (hoursBetween(nor, time) / spanHours) * 100;
  const place = (from: string, to: string): Placed => ({
    left: position(from),
    width: position(to) - position(from),
  });

  const lanes: Lane[] = [];
  for (const role of ["charter", "sale"] as const) {
    const leg = trace.legs.find((item) => item.role === role);
    if (leg?.applicability !== "applicable") continue;
    lanes.push({
      role,
      segments: leg.segments.map((source) => ({
        ...place(source.start_at, source.end_at),
        source,
      })),
    });
  }

  return {
    nor,
    spanHours,
    lanes,
    events: EVENTS.flatMap((type) => {
      const time = trace.events[type];
      return time ? [{ type, time, left: position(time) }] : [];
    }),
    ticks: buildTicks(spanHours),
    clockGap: buildClockGap(trace, place),
  };
}

function buildTicks(spanHours: number): Tick[] {
  const step = STEPS.find((candidate) => spanHours / candidate <= MAX_TICKS - 1) ?? 960;
  const count = Math.floor(spanHours / step) + 1;
  return Array.from({ length: count }, (_, index) => ({
    hours: index * step,
    left: ((index * step) / spanHours) * 100,
  }));
}

function buildClockGap(
  trace: Trace,
  place: (from: string, to: string) => Placed,
): TimelineModel["clockGap"] {
  const charter = trace.legs.find((leg) => leg.role === "charter")?.start_at;
  const sale = trace.legs.find((leg) => leg.role === "sale")?.start_at;
  if (!charter || !sale) return null;
  const hours = hoursBetween(charter, sale);
  if (hours === 0) return null;
  const saleIsLater = hours > 0;
  return {
    ...(saleIsLater ? place(charter, sale) : place(sale, charter)),
    hours: Math.abs(hours),
    later: saleIsLater ? "sale" : "charter",
  };
}
