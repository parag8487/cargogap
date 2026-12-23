import { useState } from "react";

import { useScenario, type ScenarioEvents } from "../../api/queries";
import type { Blocker, Capabilities, CaseDetail } from "../../api/schema";
import { Tabs } from "../../components/Tabs";
import { useDebounced } from "../../lib/use-debounced";
import { useTitle } from "../../lib/use-title";
import type { View } from "../../lib/use-url-state";
import { ComparisonMatrix } from "../agreements/ComparisonMatrix";
import { EvidencePanel, type Selection } from "../agreements/EvidencePanel";
import { Records } from "../agreements/Records";
import { Clocks } from "../assessment/Clocks";
import { DecisionPanel } from "../assessment/DecisionPanel";
import { HistoryPanel } from "../assessment/HistoryPanel";
import { CaseBand } from "./CaseBand";

type Panel = "evidence" | "decision" | "history";

interface WorkspaceProps {
  detail: CaseDetail;
  capabilities: Capabilities;
  view: View;
  onView: (view: View) => void;
  onDocument: (documentId: string) => void;
}

export function Workspace({ detail, capabilities, view, onView, onDocument }: WorkspaceProps) {
  const [selection, setSelection] = useState<Selection>({ role: "sale", field: "start_rule" });
  const [panel, setPanel] = useState<Panel>("evidence");
  const [scenario, setScenario] = useState<ScenarioEvents | null>(null);
  useTitle(detail.cargo_ref);
  const settled = useDebounced(scenario, 250);
  // The first question is asked at once. Later ones wait until the edits pause.
  const asked = scenario && (settled ?? scenario);
  const result = useScenario(detail.id, detail.revision, asked);
  const active = scenario
    ? {
        result: result.data,
        error: result.error,
        pending: result.isFetching || asked !== scenario,
      }
    : null;

  function resolve(blocker: Blocker) {
    const agreement = detail.agreements.find((item) => item.role === blocker.role);
    const pending = agreement?.documents.find((item) => item.operative) ?? agreement?.documents[0];
    if (pending && blocker.code !== "conflicting_versions") onDocument(pending.id);
    else onView("records");
  }

  return (
    <main className="flex flex-1 flex-col">
      <CaseBand
        detail={detail}
        scenario={active}
        readOnly={capabilities.read_only}
        onResolve={resolve}
      />
      <div className="grid flex-1 lg:grid-cols-[minmax(0,1fr)_25rem]">
        <Tabs
          label="Case views"
          items={[
            { key: "comparison", label: "Comparison" },
            { key: "records", label: "Agreements and port events" },
          ]}
          active={view}
          onChange={onView}
          className="min-w-0 bg-surface"
          panelClassName="min-w-0"
        >
          {view === "comparison" ? (
            <>
              <Clocks
                detail={detail}
                scenario={scenario}
                result={active}
                onScenario={setScenario}
              />
              <ComparisonMatrix
                agreements={detail.agreements}
                selection={panel === "evidence" ? selection : null}
                onSelect={(next) => {
                  setSelection(next);
                  setPanel("evidence");
                }}
              />
            </>
          ) : (
            <Records detail={detail} capabilities={capabilities} onDocument={onDocument} />
          )}
        </Tabs>
        <Tabs
          label="Review"
          items={[
            { key: "evidence", label: "Evidence" },
            { key: "decision", label: "Decision" },
            { key: "history", label: "History" },
          ]}
          active={panel}
          onChange={setPanel}
          className="min-w-0 border-line bg-surface max-lg:border-t lg:border-l"
          panelClassName="p-4"
        >
          {panel === "evidence" && (
            <EvidencePanel detail={detail} selection={selection} onDocument={onDocument} />
          )}
          {panel === "decision" && (
            <DecisionPanel
              detail={detail}
              capabilities={capabilities}
              scenarioActive={scenario !== null}
            />
          )}
          {panel === "history" && <HistoryPanel detail={detail} />}
        </Tabs>
      </div>
    </main>
  );
}
