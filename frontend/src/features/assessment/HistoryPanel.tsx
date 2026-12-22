import { ChevronRight, Download } from "lucide-react";

import { useAudit, useHistory } from "../../api/queries";
import type { Assessment, CaseDetail } from "../../api/schema";
import { Button } from "../../components/Button";
import { ErrorNotice } from "../../components/Notice";
import { Tag } from "../../components/Tag";
import { saveFile } from "../../lib/save-file";
import { formatAmount, formatMoment } from "../../lib/format";

export function HistoryPanel({ detail }: { detail: CaseDetail }) {
  const history = useHistory(detail.id);
  const audit = useAudit(detail.id);

  return (
    <div className="space-y-5">
      <section aria-labelledby="results-heading">
        <h2 id="results-heading" className="text-base font-semibold">
          Results
        </h2>
        <ErrorNotice error={history.error} />
        {history.data?.history.length === 0 && (
          <p className="mt-1 text-sm text-ink-2">Nothing has been calculated yet.</p>
        )}
        <ul className="divide-y divide-line">
          {history.data?.history.map((run) => (
            <ResultItem key={run.id} caseId={detail.id} run={run} />
          ))}
        </ul>
      </section>
      <section aria-labelledby="audit-heading">
        <h2 id="audit-heading" className="text-base font-semibold">
          Activity
        </h2>
        <ErrorNotice error={audit.error} />
        <ol className="mt-1 space-y-2.5 border-l border-line pl-3 text-sm">
          {audit.data?.map((event) => (
            <li key={event.id}>
              <p className="font-medium">{event.summary}</p>
              {event.reason && <p className="text-ink-2">{event.reason}</p>}
              <p className="text-xs text-ink-3">
                {event.actor}, {formatMoment(event.created_at)}
              </p>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}

function ResultItem({ caseId, run }: { caseId: string; run: Assessment }) {
  return (
    <li className="py-2 text-sm">
      <details className="group">
        <summary className="flex list-none flex-wrap items-center gap-x-2 rounded-sm hover:bg-sunken">
          <ChevronRight
            aria-hidden
            className="size-3.5 text-ink-3 transition-transform duration-100 group-open:rotate-90"
          />
          <span className="font-medium">Result {run.run_no}</span>
          <span>USD {formatAmount(run.uncovered_exposure)}</span>
          <Tag tone={run.stale_at ? "neutral" : "accent"}>
            {run.stale_at ? "Out of date" : "Current"}
          </Tag>
        </summary>
        <dl className="mt-1.5 grid grid-cols-[9rem_1fr] gap-y-0.5 border-l border-line pl-3">
          <dt className="text-ink-2">Charter demurrage</dt>
          <dd>USD {formatAmount(run.outgoing_amount)}</dd>
          <dt className="text-ink-2">Sale recovery</dt>
          <dd>{run.incoming_amount ? `USD ${formatAmount(run.incoming_amount)}` : "None"}</dd>
          <dt className="text-ink-2">Signed difference</dt>
          <dd>USD {formatAmount(run.signed_difference)}</dd>
          <dt className="text-ink-2">Calculated</dt>
          <dd>
            {formatMoment(run.created_at)} by {run.created_by}
          </dd>
          {run.stale_reason && (
            <>
              <dt className="text-ink-2">Out of date because</dt>
              <dd>{run.stale_reason}</dd>
            </>
          )}
        </dl>
        <p className="mt-1 flex gap-1 border-l border-line pl-1.5">
          {(["csv", "json"] as const).map((format) => (
            <Button
              key={format}
              tone="quiet"
              icon={Download}
              onClick={() =>
                void saveFile(
                  `/cases/${caseId}/assessments/${run.id}/export?format=${format}`,
                  `cargogap-result-${run.run_no}.${format}`,
                )
              }
            >
              {format.toUpperCase()}
              <span className="sr-only"> of result {run.run_no}</span>
            </Button>
          ))}
        </p>
      </details>
    </li>
  );
}
