import { useId, useState } from "react";

import type { ScenarioEvents } from "../../api/queries";
import type { EventSet, EventType } from "../../api/schema";
import { TimeInput } from "../../components/TimeInput";
import { addHours, hoursBetween, toLocalTime } from "../../lib/format";
import { EVENT_LABELS } from "../../lib/labels";

const EDITABLE: EventType[] = ["nor_tendered", "discharge_commenced", "hoses_disconnected"];

interface ScenarioControlsProps {
  events: EventSet["events"];
  scenario: ScenarioEvents;
  onChange: (scenario: ScenarioEvents) => void;
}

/** Edit copies of the confirmed events. The server recalculates; nothing here does arithmetic on money. */
export function ScenarioControls({ events, scenario, onChange }: ScenarioControlsProps) {
  const confirmed = (type: EventType) =>
    events.find((event) => event.event === type)?.occurred_at ?? null;
  const current = (type: EventType) => {
    const changed = scenario[type];
    return changed === undefined ? confirmed(type) : changed;
  };
  const nor = current("nor_tendered");

  function change(type: EventType, value: string | null) {
    const next = { ...scenario, [type]: value };
    const original = confirmed(type);
    const same = value !== null && original !== null && Date.parse(value) === Date.parse(original);
    if (same) {
      onChange(Object.fromEntries(Object.entries(next).filter(([key]) => key !== type)));
    } else {
      onChange(next);
    }
  }

  return (
    <fieldset className="mt-3 grid gap-x-5 gap-y-3 rounded-sm bg-accent-soft px-3 py-3 xl:grid-cols-3">
      <legend className="sr-only">Scenario events, in UTC</legend>
      {EDITABLE.map((type) => (
        <EventEditor
          key={type}
          label={EVENT_LABELS[type]}
          value={current(type)}
          nor={type === "nor_tendered" ? null : nor}
          changed={scenario[type] !== undefined}
          onChange={(value) => {
            change(type, value);
          }}
        />
      ))}
    </fieldset>
  );
}

interface EventEditorProps {
  label: string;
  value: string | null;
  /** The reference for the hour offset, or null when this event is the reference. */
  nor: string | null;
  changed: boolean;
  onChange: (value: string | null) => void;
}

function EventEditor({ label, value, nor, changed, onChange }: EventEditorProps) {
  return (
    <div className="min-w-0">
      <p className="mb-1 flex items-baseline gap-2 text-xs font-medium text-ink-2">
        {label}
        {changed && <span className="font-normal text-accent-strong">changed</span>}
        {value !== null && (
          <button
            type="button"
            onClick={() => {
              onChange(null);
            }}
            className="ml-auto font-normal text-accent underline-offset-2 hover:underline"
          >
            Remove<span className="sr-only"> {label}</span>
          </button>
        )}
      </p>
      <div className="flex flex-wrap gap-2">
        <TimeInput
          label={`${label}, date and time in UTC`}
          hideLabel
          value={value ? toLocalTime(value) : null}
          onChange={(next) => {
            onChange(next ? `${next}Z` : null);
          }}
        />
        {nor && (
          <OffsetInput
            label={`${label}, hours after NOR`}
            hours={value ? hoursBetween(nor, value) : null}
            onChange={(hours) => {
              onChange(`${toLocalTime(addHours(nor, hours))}Z`);
            }}
          />
        )}
      </div>
    </div>
  );
}

interface OffsetInputProps {
  label: string;
  hours: number | null;
  onChange: (hours: number) => void;
}

/** More than a year. Anything longer is a typing error and could leave the calendar. */
const MOST_HOURS = 10_000;

/** Typing is kept locally until it is a number, so "-" or an empty box does not move the event. */
function OffsetInput({ label, hours, onChange }: OffsetInputProps) {
  const id = useId();
  const rounded = hours === null ? null : Number(hours.toFixed(2));
  const shown = rounded === null ? "" : String(rounded);
  const [text, setText] = useState(shown);
  const [source, setSource] = useState(shown);
  const [tooFar, setTooFar] = useState(false);
  if (source !== shown) {
    // This event or NOR moved, so the typed text no longer applies.
    setSource(shown);
    setText(shown);
    setTooFar(false);
  }

  function commit() {
    const value = Number(text);
    const usable = text.trim() !== "" && !Number.isNaN(value);
    const beyond = usable && Math.abs(value) > MOST_HOURS;
    setTooFar(beyond);
    if (beyond) return;
    setText(shown);
    // The box shows rounded hours, so passing through it must not move the event to them.
    if (usable && value !== rounded) onChange(value);
  }

  return (
    <>
      <span className="relative">
        <span
          aria-hidden
          className="absolute inset-y-0 left-2 flex items-center text-sm text-ink-3"
        >
          T+
        </span>
        <input
          type="number"
          step="any"
          aria-label={label}
          aria-invalid={tooFar || undefined}
          aria-describedby={tooFar ? id : undefined}
          value={text}
          onChange={(event) => {
            setText(event.target.value);
          }}
          onBlur={commit}
          onKeyDown={(event) => {
            if (event.key === "Enter") commit();
          }}
          className="h-8 w-20 rounded-sm border border-line-strong bg-surface pr-1 pl-7 text-sm hover:border-ink-3 aria-invalid:border-bad"
        />
      </span>
      {tooFar && (
        <p id={id} className="basis-full text-xs text-bad">
          Use up to 10,000 hours.
        </p>
      )}
    </>
  );
}
