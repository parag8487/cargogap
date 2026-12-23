import { useRef, useState } from "react";

import type { EventType, Segment, Trace } from "../../api/schema";
import { cx } from "../../lib/cx";
import { formatHours, formatMoment, formatOffset, formatRate } from "../../lib/format";
import { EVENT_LABELS } from "../../lib/labels";
import { useWidth } from "../../lib/use-width";
import {
  buildTimeline,
  type Lane,
  type TimelineModel,
  type TimelineSegment,
} from "./timeline-model";

const SEGMENT_NAMES: Record<Segment["kind"], string> = {
  waiting: "Clock not started",
  free: "Allowed time",
  chargeable: "Chargeable time",
};
const SEGMENT_FILLS: Record<Segment["kind"], string> = {
  waiting: "hatch border border-line-strong/60",
  free: "bg-accent-mid",
  chargeable: "bg-accent",
};
const SHORT_EVENTS: Partial<Record<EventType, string>> = {
  nor_tendered: "NOR",
  discharge_commenced: "Discharge starts",
  hoses_disconnected: "Hoses off",
};
/** Narrower bars than this are too small to point at, so they are described but not focusable. */
const SMALLEST_TARGET = 26;
const LANE_NAMES = {
  charter: { name: "Charterparty", detail: "owed" },
  sale: { name: "Sale", detail: "recoverable" },
} as const;

export function Timeline({ trace }: { trace: Trace }) {
  const model = buildTimeline(trace);
  const plot = useRef<HTMLDivElement>(null);
  const width = useWidth(plot);
  if (!model) return null;

  return (
    <figure>
      <div className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-x-3 max-sm:grid-cols-1">
        <div className="max-sm:hidden" />
        <div ref={plot} className="relative">
          <EventMarks model={model} width={width} />
        </div>
        {model.lanes.map((lane, index) => (
          <LaneRow
            key={lane.role}
            lane={lane}
            trace={trace}
            model={model}
            width={width}
            gapBelow={index === 0 && model.lanes.length === 2}
          />
        ))}
        <div className="max-sm:hidden" />
        <Axis model={model} width={width} />
      </div>
      <figcaption className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-ink-2">
        {(["waiting", "free", "chargeable"] as const).map((kind) => (
          <span key={kind} className="flex items-center gap-1.5">
            <span aria-hidden className={cx("h-2.5 w-4 rounded-[2px]", SEGMENT_FILLS[kind])} />
            {SEGMENT_NAMES[kind]}
          </span>
        ))}
        <span className="text-ink-3">
          Hours count from notice of readiness (NOR). Times in UTC.
        </span>
      </figcaption>
    </figure>
  );
}

function EventMarks({ model, width }: { model: TimelineModel; width: number }) {
  return (
    <ul aria-label="Port events" className="relative h-10">
      {model.events.map((event, index) => {
        const next = model.events[index + 1];
        const room = (((next?.left ?? 100) - event.left) / 100) * width;
        const last = index === model.events.length - 1;
        const label = SHORT_EVENTS[event.type] ?? EVENT_LABELS[event.type];
        return (
          <li
            key={event.type}
            title={`${EVENT_LABELS[event.type]}: ${formatMoment(event.time)}`}
            style={{ left: `${event.left}%` }}
            className={cx(
              "absolute bottom-0 h-full border-ink-2 text-xs leading-4 whitespace-nowrap",
              last ? "-translate-x-full border-r pr-1.5 text-right" : "border-l pl-1.5",
            )}
          >
            {last || room > 96 ? (
              <>
                <span className="block font-medium">{label}</span>
                <span className="block text-ink-3">{formatOffset(model.nor, event.time)}</span>
              </>
            ) : (
              <span className="block font-medium">{room > 34 ? label.slice(0, 3) : ""}</span>
            )}
          </li>
        );
      })}
    </ul>
  );
}

interface LaneRowProps {
  lane: Lane;
  trace: Trace;
  model: TimelineModel;
  width: number;
  gapBelow: boolean;
}

function LaneRow({ lane, trace, model, width, gapBelow }: LaneRowProps) {
  const leg = trace.legs.find((item) => item.role === lane.role);
  const rate = leg?.daily_rate ? `at USD ${formatRate(leg.daily_rate)} a day` : "";
  return (
    <>
      <div className="flex flex-col justify-center text-sm leading-4 max-sm:mt-2 max-sm:mb-1 max-sm:flex-row max-sm:justify-start max-sm:gap-1.5">
        <span className="font-medium">{LANE_NAMES[lane.role].name}</span>
        <span className="text-xs text-ink-3 max-sm:leading-4">{LANE_NAMES[lane.role].detail}</span>
      </div>
      <div className="relative h-9">
        <EventRules model={model} />
        {lane.segments.map((segment) => (
          <SegmentBar
            key={segment.source.kind}
            segment={segment}
            nor={model.nor}
            lane={LANE_NAMES[lane.role].name}
            room={(segment.width / 100) * width}
            rate={rate}
          />
        ))}
      </div>
      {gapBelow && (
        <>
          <div className="max-sm:hidden" />
          <ClockGap model={model} width={width} />
        </>
      )}
    </>
  );
}

interface SegmentBarProps {
  segment: TimelineSegment;
  nor: string;
  lane: string;
  room: number;
  rate: string;
}

function SegmentBar({ segment, nor, lane, room, rate }: SegmentBarProps) {
  const [open, setOpen] = useState(false);
  const { kind, hours, start_at, end_at } = segment.source;
  const range = `${formatOffset(nor, start_at)} to ${formatOffset(nor, end_at)}`;
  const text = visibleLabel(kind, formatHours(hours), rate, room);
  const alignRight = segment.left > 50;
  const place = { left: `${segment.left}%`, width: `${segment.width}%` };
  const description = `${lane}, ${SEGMENT_NAMES[kind].toLowerCase()}: ${formatHours(hours)}, ${range}`;

  if (room < SMALLEST_TARGET) {
    return (
      <div role="img" aria-label={description} className="absolute inset-y-0.5" style={place}>
        <span
          className={cx("absolute inset-y-0 right-px left-px rounded-[2px]", SEGMENT_FILLS[kind])}
        />
      </div>
    );
  }
  return (
    <div className="absolute inset-y-0.5" style={place}>
      <button
        type="button"
        aria-label={`${text || SEGMENT_NAMES[kind]}. ${description}`}
        onMouseEnter={() => {
          setOpen(true);
        }}
        onMouseLeave={() => {
          setOpen(false);
        }}
        onFocus={() => {
          setOpen(true);
        }}
        onBlur={() => {
          setOpen(false);
        }}
        className={cx(
          "absolute inset-y-0 right-px left-px cursor-default overflow-hidden rounded-[2px] px-1.5 text-left text-xs font-medium whitespace-nowrap",
          SEGMENT_FILLS[kind],
          kind === "chargeable" ? "text-white" : "text-ink",
        )}
      >
        {text}
      </button>
      {open && (
        <div
          role="tooltip"
          className={cx(
            "pointer-events-none absolute top-full z-10 mt-1.5 w-max max-w-64 rounded-sm bg-ink px-2.5 py-1.5 text-xs text-white shadow-float",
            alignRight ? "right-0" : "left-0",
          )}
        >
          <p className="font-medium">
            {SEGMENT_NAMES[kind]}: {formatHours(hours)}
          </p>
          <p>{range}</p>
          <p>{formatMoment(start_at)}</p>
          <p>to {formatMoment(end_at)}</p>
        </div>
      )}
    </div>
  );
}

/** As much of the label as the bar has room for. The tooltip and table always have all of it. */
function visibleLabel(kind: Segment["kind"], hours: string, rate: string, room: number): string {
  if (kind === "waiting" || room <= 44) return "";
  if (kind === "free") return room > 100 ? `${hours} allowed` : hours;
  return room > 230 ? `${hours} chargeable ${rate}` : hours;
}

/** Mark the stretch where only one clock is running: the reason the two amounts differ. */
function ClockGap({ model, width }: { model: TimelineModel; width: number }) {
  const gap = model.clockGap;
  if (!gap) return <div className="h-3" />;
  const text = `${gap.later === "sale" ? "Sale" : "Charter"} clock starts ${formatHours(gap.hours)} later`;
  const endsAt = ((gap.left + gap.width) / 100) * width;
  const fitsRight = width - endsAt > 190;
  return (
    <div className="relative h-7">
      <EventRules model={model} />
      <div
        aria-hidden
        style={{ left: `${gap.left}%`, width: `${gap.width}%` }}
        className="absolute inset-y-0 border-x-2 border-bad"
      >
        <span className="absolute inset-x-0 top-1/2 h-0.5 -translate-y-1/2 bg-bad" />
      </div>
      <p
        style={fitsRight ? { left: `${gap.left + gap.width}%` } : { right: `${100 - gap.left}%` }}
        className="absolute inset-y-0 flex items-center px-2 text-xs font-medium whitespace-nowrap text-bad"
      >
        <span className="bg-surface px-0.5">{text}</span>
      </p>
    </div>
  );
}

/** Hairlines that carry the port events down through the lanes. */
function EventRules({ model }: { model: TimelineModel }) {
  return model.events.map((event) => (
    <span
      key={event.type}
      aria-hidden
      style={{ left: `${event.left}%` }}
      className={cx(
        "absolute -inset-y-px w-px bg-ink-2/35",
        event.left === 100 && "-translate-x-full",
      )}
    />
  ));
}

function Axis({ model, width }: { model: TimelineModel; width: number }) {
  const spacing = model.ticks[1] ? (model.ticks[1].left / 100) * width : width;
  const every = Math.max(1, Math.ceil(44 / Math.max(spacing, 1)));
  return (
    <div aria-hidden className="relative mt-1 h-5 border-t border-line-strong">
      {model.ticks.map(
        (tick, index) =>
          index % every === 0 && (
            <span
              key={tick.hours}
              style={{ left: `${tick.left}%` }}
              className={cx(
                "absolute top-0 pt-1 text-2xs whitespace-nowrap text-ink-3 before:absolute before:top-0 before:h-1 before:w-px before:bg-line-strong",
                tick.left === 0
                  ? "before:left-0"
                  : tick.left > 97
                    ? "-translate-x-full before:right-0"
                    : "-translate-x-1/2 before:left-1/2",
              )}
            >
              {tick.hours} h
            </span>
          ),
      )}
    </div>
  );
}
