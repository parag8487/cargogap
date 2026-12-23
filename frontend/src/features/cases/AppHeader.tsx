import { FlaskConical, Plus } from "lucide-react";
import { useState } from "react";

import { useLoadSample } from "../../api/queries";
import type { Capabilities, CaseSummary } from "../../api/schema";
import { Button } from "../../components/Button";
import { ErrorNotice } from "../../components/Notice";
import { REVIEW_LABELS } from "../../lib/labels";
import { NewCaseDialog } from "./NewCaseDialog";

interface AppHeaderProps {
  capabilities: Capabilities;
  cases: CaseSummary[];
  caseId: string | null;
  onOpen: (caseId: string) => void;
}

export function AppHeader({ capabilities, cases, caseId, onOpen }: AppHeaderProps) {
  const [creating, setCreating] = useState(false);
  const loadSample = useLoadSample();
  const current = cases.find((item) => item.id === caseId);
  const hasSample = cases.some((item) => item.mode === "sample");

  return (
    <header className="bg-bar text-white">
      <div className="flex min-h-12 flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2">
        <p className="flex items-center gap-2 text-lg font-semibold">
          <Mark />
          CargoGap
        </p>
        {cases.length > 0 && (
          <label className="flex min-w-0 items-center gap-2 text-sm">
            <span className="sr-only">Cargo case</span>
            <select
              value={caseId ?? ""}
              onChange={(event) => {
                onOpen(event.target.value);
              }}
              className="h-8 max-w-52 min-w-0 rounded-sm border border-bar-line bg-bar px-2 text-white hover:border-bar-ink focus-visible:outline-white"
            >
              {!current && <option value={caseId ?? ""}>Choose a case</option>}
              {cases.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
        )}
        {current && (
          <p className="flex flex-wrap items-center gap-x-3 text-sm text-bar-ink">
            <span className="flex items-center gap-1.5">
              {current.mode === "sample" && <FlaskConical aria-hidden className="size-3.5" />}
              {current.mode === "sample" ? "Synthetic sample, pre-reviewed" : "Working case"}
            </span>
            <span aria-hidden className="h-3.5 w-px bg-bar-line max-sm:hidden" />
            <span>
              Review: <span className="text-white">{REVIEW_LABELS[current.review_status]}</span>
            </span>
          </p>
        )}
        <div className="ml-auto flex items-center gap-2 max-sm:ml-0">
          {capabilities.read_only ? (
            <p className="text-sm text-bar-ink">
              Read-only sample. Scenarios work, changes do not.
            </p>
          ) : (
            // Without a case, the start screen offers the same two actions with an explanation.
            cases.length > 0 && (
              <>
                <Button
                  tone="onBar"
                  busy={loadSample.isPending}
                  onClick={() => {
                    loadSample.mutate(hasSample, {
                      onSuccess: (created) => {
                        onOpen(created.id);
                      },
                    });
                  }}
                >
                  {hasSample ? "New sample copy" : "Load sample"}
                </Button>
                <Button
                  tone="onBar"
                  icon={Plus}
                  onClick={() => {
                    setCreating(true);
                  }}
                >
                  New case
                </Button>
              </>
            )
          )}
        </div>
      </div>
      {loadSample.error && (
        <div className="px-4 pb-3">
          <ErrorNotice error={loadSample.error} />
        </div>
      )}
      {creating && (
        <NewCaseDialog
          onClose={() => {
            setCreating(false);
          }}
          onCreated={onOpen}
        />
      )}
    </header>
  );
}

/** Two clocks on one scale, the lower one starting later. */
function Mark() {
  return (
    <svg aria-hidden viewBox="0 0 20 14" className="h-3.5 w-5">
      <rect width="20" height="5" className="fill-white" />
      <rect x="8" y="9" width="12" height="5" className="fill-accent-mid" />
    </svg>
  );
}
