import { FileUp, PencilLine } from "lucide-react";
import { useState } from "react";

import { useImportEvents } from "../../api/queries";
import type { CaseDetail, EventSet } from "../../api/schema";
import { Button } from "../../components/Button";
import { ErrorNotice, Notice } from "../../components/Notice";
import { Tag } from "../../components/Tag";
import { formatMoment, formatOffset } from "../../lib/format";
import { EVENT_LABELS } from "../../lib/labels";
import { ConfirmEventsForm, ManualEventsForm } from "./EventForms";
import { ImportDialog } from "./ImportDialog";

const SOURCES: Record<EventSet["source"], string> = {
  sample: "Synthetic statement of facts",
  sof_csv: "Statement of facts, CSV",
  sof_json: "Statement of facts, JSON",
  manual: "Entered by hand",
};

export function PortEvents({ detail, readOnly }: { detail: CaseDetail; readOnly: boolean }) {
  const [mode, setMode] = useState<"import" | "manual" | null>(null);
  const importEvents = useImportEvents(detail.id);
  const { confirmed, proposed, history } = detail.events;
  const earlier = history.filter((item) => item.state === "superseded");

  return (
    <section aria-labelledby="events-heading" className="px-4 py-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="events-heading" className="mr-auto text-base font-semibold">
          Port events
        </h2>
        <Button
          icon={PencilLine}
          tone="quiet"
          disabled={readOnly}
          onClick={() => {
            setMode(mode === "manual" ? null : "manual");
          }}
        >
          {confirmed ? "Correct events" : "Enter events"}
        </Button>
        <Button
          icon={FileUp}
          tone={confirmed ? "quiet" : "secondary"}
          disabled={readOnly}
          onClick={() => {
            importEvents.reset();
            setMode("import");
          }}
        >
          Import statement of facts
        </Button>
      </div>

      {mode === "import" && (
        <ImportDialog
          busy={importEvents.isPending}
          error={importEvents.error}
          onClose={() => {
            setMode(null);
          }}
          onFile={(file) => {
            importEvents.mutate(file, {
              onSuccess: () => {
                setMode(null);
              },
            });
          }}
        />
      )}
      {mode === "manual" && (
        <ManualEventsForm
          detail={detail}
          onDone={() => {
            setMode(null);
          }}
        />
      )}

      {proposed && mode !== "manual" && (
        <div className="mt-3 rounded-sm border border-warn-line">
          <div className="bg-warn-soft px-3 py-2">
            <h3 className="text-sm font-semibold">
              Version {proposed.version_no} is waiting for confirmation
            </h3>
            <p className="text-sm text-ink-2">
              Imported from {proposed.source_name}. It has no effect until you confirm it.
            </p>
          </div>
          <div className="px-3 py-2">
            <EventTable set={proposed} />
            <ConfirmEventsForm
              key={proposed.id}
              detail={detail}
              proposed={proposed}
              readOnly={readOnly}
            />
          </div>
        </div>
      )}

      {confirmed ? (
        <div className="mt-3">
          <p className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-medium">Version {confirmed.version_no}</span>
            <Tag tone="accent">Confirmed</Tag>
            <span className="text-ink-2">
              {SOURCES[confirmed.source]}, confirmed by {confirmed.reviewed_by}
            </span>
          </p>
          <EventTable set={confirmed} />
          <p className="mt-2 text-sm text-ink-2">
            NOR {confirmed.nor_validity === "valid" ? "confirmed valid" : confirmed.nor_validity}.{" "}
            {confirmed.basis}
          </p>
        </div>
      ) : (
        !proposed &&
        mode !== "manual" && (
          <Notice tone="info" className="mt-3" title="No port events yet">
            <p className="text-ink-2">
              Import a statement of facts as CSV or JSON, or enter the times by hand.
            </p>
          </Notice>
        )
      )}
      <ErrorNotice error={mode === null ? importEvents.error : null} />

      {earlier.length > 0 && (
        <details className="mt-3 text-sm">
          <summary className="w-fit text-ink-2">
            {earlier.length} earlier {earlier.length === 1 ? "version" : "versions"}
          </summary>
          {earlier.map((set) => (
            <div key={set.id} className="mt-2 border-l border-line pl-3">
              <p className="text-ink-2">
                Version {set.version_no}, {SOURCES[set.source].toLowerCase()}, created{" "}
                {formatMoment(set.created_at)}
              </p>
              <EventTable set={set} />
            </div>
          ))}
        </details>
      )}
    </section>
  );
}

function EventTable({ set }: { set: EventSet }) {
  const nor = set.events.find((event) => event.event === "nor_tendered")?.occurred_at;
  return (
    <div className="relative mt-1 overflow-x-auto">
      <table className="w-full text-sm sm:min-w-xl">
        <caption className="sr-only">Port events, version {set.version_no}</caption>
        <thead>
          <tr className="border-b border-line-strong text-left text-ink-2">
            <th scope="col" className="py-1.5 pr-3 font-medium">
              Event
            </th>
            <th scope="col" className="py-1.5 pr-3 font-medium">
              UTC
            </th>
            <th scope="col" className="py-1.5 pr-3 font-medium">
              From NOR
            </th>
            <th scope="col" className="py-1.5 font-medium max-sm:hidden">
              As recorded
            </th>
          </tr>
        </thead>
        <tbody>
          {set.events.map((event) => (
            <tr key={event.event} className="border-b border-line align-top">
              <th scope="row" className="py-1.5 pr-3 text-left font-medium">
                {EVENT_LABELS[event.event]}
              </th>
              <td className="py-1.5 pr-3">
                <span className="whitespace-nowrap">{formatMoment(event.occurred_at)}</span>
                <span className="block text-xs text-ink-3 sm:hidden">
                  <span className="whitespace-nowrap">As {event.original_text}</span>
                  {event.remark && <span className="block">{event.remark}</span>}
                </span>
              </td>
              <td className="py-1.5 pr-3 whitespace-nowrap">
                {nor ? formatOffset(nor, event.occurred_at) : ""}
              </td>
              <td className="py-1.5 text-ink-2 max-sm:hidden">
                {event.original_text}
                {event.remark && <span className="block text-xs text-ink-3">{event.remark}</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
