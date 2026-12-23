import { FileText, TriangleAlert } from "lucide-react";

import { useDocument } from "../../api/queries";
import type {
  Applicability,
  CaseDetail,
  Evidence,
  OperativeTerm,
  Role,
  Snapshot,
  StartRule,
  TermField,
} from "../../api/schema";
import { Button } from "../../components/Button";
import { ErrorNotice } from "../../components/Notice";
import { formatHours, formatMoment, formatRate } from "../../lib/format";
import {
  APPLICABILITY_LABELS,
  FIELD_LABELS,
  ORIGIN_LABELS,
  ROLE_LABELS,
  START_RULE_LABELS,
} from "../../lib/labels";
import { competingVersions } from "./comparison";
import { PageView } from "./PageView";

export interface Selection {
  role: Role;
  field: TermField;
}

/** Fields whose evidence belongs together, so the reviewer sees the whole rule at once. */
const RELATED: Partial<Record<TermField, TermField[]>> = {
  start_rule: ["nor_delay_hours", "late_nor_delay_hours"],
  daily_rate: ["currency"],
};

interface EvidencePanelProps {
  detail: CaseDetail;
  selection: Selection;
  onDocument: (documentId: string) => void;
}

export function EvidencePanel({ detail, selection, onDocument }: EvidencePanelProps) {
  const agreement = detail.agreements.find((item) => item.role === selection.role);
  const term = agreement?.operative[selection.field];
  if (!agreement || !term) {
    return (
      <div className="text-sm">
        <h2 className="text-base font-semibold">
          {ROLE_LABELS[selection.role]}: {FIELD_LABELS[selection.field].toLowerCase()}
        </h2>
        <p className="mt-1 text-ink-2">
          {agreement && competingVersions(agreement).length > 0
            ? "Several accepted versions conflict, so no value is in force. Settle which one applies, then the supporting paragraph appears here."
            : "There is no reviewed value yet. Upload the agreement and approve its terms, then the supporting paragraph appears here."}
        </p>
      </div>
    );
  }
  const related = (RELATED[selection.field] ?? []).flatMap((field) => {
    const value = agreement.operative[field];
    return value ? [{ field, term: value }] : [];
  });
  // The related value that decides this case is the most useful paragraph to open on.
  const lead = related.findLast((item) => item.field === "late_nor_delay_hours")?.term ?? term;
  const document = agreement.documents.find((item) => item.id === lead.document_id);

  return (
    <div className="space-y-4">
      <div>
        <p className="text-sm text-ink-2">
          {ROLE_LABELS[selection.role]}, {FIELD_LABELS[selection.field].toLowerCase()}
        </p>
        <h2 className="text-base font-semibold">{describeValue(selection.field, term.value)}</h2>
        {related.length > 0 && (
          <dl className="mt-1 text-sm">
            {related.map((item) => (
              <div key={item.field} className="flex justify-between gap-3 py-0.5">
                <dt className="text-ink-2">{FIELD_LABELS[item.field].replace(" (hours)", "")}</dt>
                <dd className="font-medium">{describeValue(item.field, item.term.value)}</dd>
              </div>
            ))}
          </dl>
        )}
        {selection.role === "purchase" && term.value === "not_applicable" && (
          <p className="mt-1 text-sm text-ink-2">
            The purchase is left out of the subtraction because of the clause below. It is not
            counted as a recovery of zero.
          </p>
        )}
      </div>

      {lead.evidence && (
        <Quote
          detail={detail}
          term={lead}
          evidence={lead.evidence}
          review={document?.approved ?? null}
        />
      )}

      <Button
        icon={FileText}
        onClick={() => {
          onDocument(lead.document_id);
        }}
      >
        Open {lead.document_label} to correct it
      </Button>
    </div>
  );
}

interface QuoteProps {
  detail: CaseDetail;
  term: OperativeTerm;
  evidence: Evidence;
  review: Snapshot | null;
}

function Quote({ detail, term, evidence, review }: QuoteProps) {
  const document = useDocument(detail.id, evidence.document_id);
  return (
    <>
      <figure>
        <blockquote className="border-l-2 border-accent pl-3">{evidence.text}</blockquote>
        <figcaption className="mt-1 pl-3.5 text-xs text-ink-3">
          {term.document_label}, page {evidence.page}, paragraph {evidence.ref}
        </figcaption>
      </figure>
      {!evidence.value_in_text && (
        <p className="flex gap-1.5 text-sm text-warn">
          <TriangleAlert aria-hidden className="mt-0.5 size-3.5 shrink-0" />
          The value does not appear in this paragraph. Check the reviewer&rsquo;s reason below.
        </p>
      )}
      <ErrorNotice error={document.error} />
      {document.isPending && (
        // As tall as the page that replaces it, so that nothing below jumps.
        <p
          role="status"
          className="h-56 rounded-sm border border-line-strong p-3 text-sm text-ink-3"
        >
          Loading page {evidence.page}
        </p>
      )}
      {document.data && (
        <PageView
          caseId={detail.id}
          documentId={evidence.document_id}
          label={term.document_label}
          page={evidence.page}
          spans={document.data.spans}
          highlight={evidence.span_id}
          zoom={1.28}
          className="h-56"
        />
      )}
      <dl className="grid grid-cols-[6.5rem_1fr] gap-y-1 text-sm">
        <dt className="text-ink-2">Source</dt>
        <dd>
          {ORIGIN_LABELS[evidence.origin]}
          {evidence.corrected && ", corrected"}
        </dd>
        {review?.reviewed_by && review.reviewed_at && (
          <>
            <dt className="text-ink-2">Approved</dt>
            <dd>
              {review.reviewed_by}, {formatMoment(review.reviewed_at)}
            </dd>
          </>
        )}
        {review?.rationale && (
          <>
            <dt className="text-ink-2">Reason</dt>
            <dd>{review.rationale}</dd>
          </>
        )}
      </dl>
    </>
  );
}

export function describeValue(field: TermField, value: string): string {
  switch (field) {
    case "applicability":
      return APPLICABILITY_LABELS[value as Applicability];
    case "start_rule":
      return START_RULE_LABELS[value as StartRule];
    case "daily_rate":
      return `${formatRate(value)} per 24 h`;
    case "allowed_hours":
    case "nor_delay_hours":
    case "late_nor_delay_hours":
      return formatHours(value);
    default:
      return value;
  }
}
