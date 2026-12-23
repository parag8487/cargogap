import { Crosshair } from "lucide-react";
import { useState } from "react";

import { useOpenedRevision, useReviewVersion } from "../../api/queries";
import type { CaseDetail, DocumentDetail } from "../../api/schema";
import { Button } from "../../components/Button";
import { Help } from "../../components/Help";
import { SelectField, TextAreaField } from "../../components/fields";
import { ErrorNotice, Notice } from "../../components/Notice";
import { formatMoment } from "../../lib/format";
import { STATUS_LABELS } from "../../lib/labels";
import type { Picking } from "./DocumentReview";

interface VersionDecisionProps {
  detail: CaseDetail;
  document: DocumentDetail;
  readOnly: boolean;
  onShow: (spanId: string) => void;
  onPick: (picking: Picking | null) => void;
}

/** Decide whether this version is in force. Separate from approving what it says. */
export function VersionDecision({
  detail,
  document,
  readOnly,
  onShow,
  onPick,
}: VersionDecisionProps) {
  const review = useReviewVersion(detail.id);
  const revision = useOpenedRevision(detail);
  const rivals = (
    detail.agreements.find((item) => item.role === document.role)?.documents ?? []
  ).filter((other) => other.id !== document.id && other.kind === document.kind && other.operative);
  const [spanId, setSpanId] = useState(
    document.acceptance_span_id ?? document.suggested_acceptance_span_id,
  );
  const [supersedes, setSupersedes] = useState(rivals[0]?.id ?? "");
  const [rationale, setRationale] = useState("");
  const span = document.spans.find((item) => item.id === spanId);
  const isDraft = document.declared_status === "draft";
  const reason = rationale.trim();

  function decide(decision: "accept" | "reject") {
    onPick(null);
    review.mutate(
      {
        document_id: document.id,
        kind: document.kind,
        body: {
          expected_revision: revision.expected(),
          decision,
          acceptance_span_id: decision === "accept" ? spanId : null,
          supersedes_id: decision === "accept" && supersedes ? supersedes : null,
          rationale: reason,
        },
      },
      { onError: revision.onError },
    );
  }

  return (
    <section aria-labelledby="version-heading" className="space-y-3 p-4">
      <div>
        <div className="flex items-center gap-1">
          <h2 id="version-heading" className="text-base font-semibold">
            Is this version in force?
          </h2>
          <Help topic="inForce" />
        </div>
        <p className="text-sm text-ink-2">
          {document.status_by && document.status_at
            ? `${STATUS_LABELS[document.status]} by ${document.status_by}, ${formatMoment(document.status_at)}. ${document.status_reason ?? ""}`
            : "Not accepted yet. It has no effect on the calculation."}
        </p>
      </div>

      {document.status !== "accepted" && isDraft && (
        <Notice tone="warn" title="This document says it is a draft">
          <p className="text-ink-2">
            It cannot be accepted. Upload the executed version and accept that one.
          </p>
        </Notice>
      )}
      {document.status !== "accepted" && !isDraft && (
        <>
          <div className="text-sm">
            <p className="mb-1 text-xs font-medium text-ink-2">Paragraph that records acceptance</p>
            <div className="flex items-start gap-2">
              {span ? (
                <button
                  type="button"
                  onClick={() => {
                    onShow(span.id);
                  }}
                  className="min-w-0 flex-1 border-l-2 border-accent pl-2 text-left hover:bg-sunken"
                >
                  <span className="font-medium text-accent">{span.ref}</span> {span.text}
                </button>
              ) : (
                <p className="flex-1 text-warn">None found. Cite one before accepting.</p>
              )}
              <Button
                tone="quiet"
                icon={Crosshair}
                onClick={() => {
                  onPick({
                    target: "acceptance",
                    apply: (picked) => {
                      setSpanId(picked.id);
                    },
                  });
                }}
              >
                {span ? "Change" : "Cite"}
              </Button>
            </div>
          </div>
          {rivals.length > 0 && (
            <SelectField
              label="Effect on the version now in force"
              value={supersedes}
              onChange={(event) => {
                setSupersedes(event.target.value);
              }}
            >
              {rivals.map((rival) => (
                <option key={rival.id} value={rival.id}>
                  Replaces {rival.label}
                </option>
              ))}
              <option value="">Both stay in force</option>
            </SelectField>
          )}
        </>
      )}

      <TextAreaField
        label="Reason"
        rows={2}
        value={rationale}
        maxLength={2000}
        onChange={(event) => {
          setRationale(event.target.value);
        }}
      />
      <ErrorNotice error={review.error} />
      <div className="flex flex-wrap items-center gap-2">
        {document.status !== "accepted" && (
          <Button
            tone="primary"
            busy={review.isPending && review.variables.body.decision === "accept"}
            disabled={readOnly || isDraft || !span || reason.length < 3 || review.isPending}
            onClick={() => {
              decide("accept");
            }}
          >
            Accept version
          </Button>
        )}
        {document.status !== "rejected" && (
          <Button
            tone="danger"
            busy={review.isPending && review.variables.body.decision === "reject"}
            disabled={readOnly || reason.length < 3 || review.isPending}
            onClick={() => {
              decide("reject");
            }}
          >
            {document.status === "accepted" ? "Withdraw acceptance" : "Reject version"}
          </Button>
        )}
        {reason.length < 3 && (
          <p className="text-sm text-ink-3">Give a reason to record a decision.</p>
        )}
      </div>
    </section>
  );
}
