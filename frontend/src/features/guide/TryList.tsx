import { useState } from "react";

import type { ScenarioEvents } from "../../api/queries";
import type { EventSet } from "../../api/schema";
import { Button } from "../../components/Button";
import { addHours, toLocalTime } from "../../lib/format";
import { remember, remembers } from "../../lib/remembered";

interface TryListProps {
  events: EventSet["events"];
  onScenario: (scenario: ScenarioEvents) => void;
  /** Null where nothing can be uploaded. */
  onAmendment: (() => void) | null;
}

/** Three changes that show what the application does, one click each. */
export function TryList({ events, onScenario, onAmendment }: TryListProps) {
  const [hidden, setHidden] = useState(() => remembers("try-list-hidden"));
  const nor = events.find((event) => event.event === "nor_tendered")?.occurred_at;
  if (hidden || !nor) return null;

  return (
    <section
      aria-labelledby="try-heading"
      className="flex flex-wrap items-center gap-2 border-b border-line bg-canvas px-4 py-3"
    >
      <h2 id="try-heading" className="mr-1 text-sm font-semibold max-sm:basis-full">
        Try it on this sample
      </h2>
      <Button
        onClick={() => {
          onScenario({ discharge_commenced: `${toLocalTime(addHours(nor, 12))}Z` });
        }}
      >
        Unload sooner, after 12 hours
      </Button>
      <Button
        onClick={() => {
          onScenario({ hoses_disconnected: null });
        }}
      >
        Remove the finish time
      </Button>
      {onAmendment && <Button onClick={onAmendment}>Add the signed amendment</Button>}
      <Button
        tone="quiet"
        className="ml-auto max-sm:ml-0"
        onClick={() => {
          remember("try-list-hidden");
          setHidden(true);
        }}
      >
        Hide
      </Button>
    </section>
  );
}
