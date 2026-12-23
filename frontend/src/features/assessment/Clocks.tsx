import { RotateCcw } from "lucide-react";
import { useState } from "react";

import type { ScenarioEvents } from "../../api/queries";
import type { CaseDetail } from "../../api/schema";
import { Button } from "../../components/Button";
import { Help } from "../../components/Help";
import { cx } from "../../lib/cx";
import type { ActiveScenario } from "../cases/CaseBand";
import { ScenarioControls } from "./ScenarioControls";
import { Timeline } from "./Timeline";
import { TimelineTable } from "./TimelineTable";

interface ClocksProps {
  detail: CaseDetail;
  scenario: ScenarioEvents | null;
  result: ActiveScenario | null;
  onScenario: (scenario: ScenarioEvents | null) => void;
}

/** When each agreement starts charging for time, and what happens if the events change. */
export function Clocks({ detail, scenario, result, onScenario }: ClocksProps) {
  const [asTable, setAsTable] = useState(false);
  const answer = result?.result ?? (result?.pending === false ? null : detail.assessment);
  const trace = answer?.trace;
  const hasClocks = trace !== undefined && trace.legs.length > 0;
  const outdated = !scenario && hasClocks && detail.assessment?.stale_at != null;
  const confirmed = detail.events.confirmed;
  const changed = scenario !== null && Object.keys(scenario).length > 0;

  return (
    <section
      aria-labelledby="clocks-heading"
      data-tour="clocks"
      className="scroll-mt-4 border-b border-line px-4 py-4"
    >
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <h2 id="clocks-heading" className="text-base font-semibold">
          When each clock runs
        </h2>
        <Help topic="clocks" className="-ml-3" />
        {hasClocks && (
          <button
            type="button"
            onClick={() => {
              setAsTable(!asTable);
            }}
            className="text-sm font-medium text-accent underline-offset-2 hover:underline"
          >
            {asTable ? "Show as chart" : "Show as table"}
          </button>
        )}
        <div className="ml-auto flex items-center gap-2">
          {scenario && (
            <Button
              tone="quiet"
              icon={RotateCcw}
              disabled={!changed}
              onClick={() => {
                onScenario({});
              }}
            >
              Reset events
            </Button>
          )}
          <button
            type="button"
            role="switch"
            aria-checked={scenario !== null}
            disabled={!confirmed}
            onClick={() => {
              onScenario(scenario ? null : {});
            }}
            data-tour="what-if"
            className="flex h-8 scroll-mt-4 items-center gap-2 rounded-sm px-1 text-sm font-medium disabled:cursor-not-allowed disabled:text-ink-3"
          >
            <span
              aria-hidden
              className={cx(
                "flex h-4.5 w-8 items-center rounded-full border p-0.5 transition-colors duration-100",
                scenario ? "border-accent bg-accent" : "border-line-strong bg-sunken",
              )}
            >
              <span
                className={cx(
                  "size-3 rounded-full transition-transform duration-100",
                  scenario ? "translate-x-3.5 bg-white" : "bg-line-strong",
                )}
              />
            </span>
            What-if
          </button>
          <Help topic="whatIf" className="-ml-1" />
        </div>
      </div>
      {outdated && (
        <p className="mt-1 text-sm text-warn">
          These clocks belong to result {detail.assessment?.run_no}, which is out of date.
        </p>
      )}
      {!confirmed && (
        <p className="mt-1 text-sm text-ink-3">
          What-if needs confirmed port events to start from.
        </p>
      )}

      {scenario && confirmed && (
        <ScenarioControls events={confirmed.events} scenario={scenario} onChange={onScenario} />
      )}

      <div className="mt-4">
        {hasClocks ? (
          asTable ? (
            <TimelineTable trace={trace} />
          ) : (
            <Timeline trace={trace} />
          )
        ) : (
          <p className="rounded-sm border border-dashed border-line-strong px-4 py-8 text-center text-sm text-ink-2">
            {result?.error
              ? "The clocks return once the problem above is solved."
              : scenario
                ? "The clocks appear once the scenario has every event it needs."
                : "The clocks appear after the first calculation."}
          </p>
        )}
      </div>
    </section>
  );
}
