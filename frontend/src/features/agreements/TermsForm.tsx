import { Crosshair, Quote as QuoteIcon, TriangleAlert } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type SubmitEvent } from "react";

import { ApiError } from "../../api/client";
import { useOpenedRevision, useReviewTerms } from "../../api/queries";
import type { CaseDetail, DocumentDetail, Span, TermField } from "../../api/schema";
import { termFieldSchema } from "../../api/schema";
import { Button } from "../../components/Button";
import { SelectField, TextAreaField, TextField } from "../../components/fields";
import { ErrorNotice } from "../../components/Notice";
import { APPLICABILITY_LABELS, FIELD_LABELS, START_RULE_LABELS } from "../../lib/labels";
import type { Picking } from "./DocumentReview";
import { FlagList } from "./FlagList";
import { visibleFields, type Draft } from "./term-fields";
import {
  citationsOf,
  hasUnsavedTerms,
  isChanged,
  sourceOf,
  termsDraftKey,
  valuesOf,
  type Unsaved,
} from "./terms-draft";

interface TermsFormProps {
  detail: CaseDetail;
  document: DocumentDetail;
  readOnly: boolean;
  onShow: (spanId: string) => void;
  onPick: (picking: Picking | null) => void;
}

export function TermsForm({ detail, document, readOnly, onShow, onPick }: TermsFormProps) {
  const review = useReviewTerms(detail.id);
  const source = sourceOf(document);
  const cache = useQueryClient();
  const [draftKey] = useState(() => termsDraftKey(document));
  const [unsaved] = useState(() => cache.getQueryData<Unsaved>(draftKey));
  const [values, setValues] = useState<Draft>(() => unsaved?.values ?? valuesOf(source));
  const [citations, setCitations] = useState<Draft>(
    () => unsaved?.citations ?? citationsOf(source),
  );
  const [rationale, setRationale] = useState(unsaved?.rationale ?? "");
  const [dismissals, setDismissals] = useState(unsaved?.dismissals ?? {});
  const revision = useOpenedRevision(
    detail,
    hasUnsavedTerms(document, unsaved) ? unsaved?.revision : undefined,
  );
  useEffect(() => {
    cache.setQueryData<Unsaved>(draftKey, {
      values,
      citations,
      rationale,
      dismissals,
      revision: revision.opened,
    });
  }, [cache, draftKey, values, citations, rationale, dismissals, revision.opened]);

  const starting = valuesOf(source);
  const fields = visibleFields(document.role, values, starting);
  const stated = fields.filter((field) => values[field]?.trim());
  const byHand = stated.filter((field) => values[field]?.trim() !== starting[field]);
  const uncited = stated.filter((field) => !citations[field]);
  const needsReason =
    byHand.length > 0 ||
    termFieldSchema.options.some((field) => starting[field] && !values[field]?.trim());
  const recited = stated.some((field) => citations[field] !== citationsOf(source)[field]);
  const settled = Object.values(dismissals).some((reason) => reason.trim() !== "");
  const alreadyApproved = source !== null && source.state === "approved";
  const unchanged = alreadyApproved && !needsReason && !recited && !settled;
  const problems = review.error instanceof ApiError ? review.error.fields : [];

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    onPick(null);
    const chosen = (draft: Draft): Draft =>
      Object.fromEntries(
        stated.flatMap((field) => (draft[field] ? [[field, draft[field].trim()]] : [])),
      );
    review.mutate(
      {
        expected_revision: revision.expected(),
        document_id: document.id,
        based_on_id: source?.id ?? null,
        values: chosen(values),
        evidence: chosen(citations),
        rationale: rationale.trim() || null,
        dismissed_flags: Object.entries(dismissals).flatMap(([flag_id, reason]) =>
          reason.trim() ? [{ flag_id, reason: reason.trim() }] : [],
        ),
      },
      { onError: revision.onError },
    );
  }

  if (document.status === "rejected") {
    return (
      <p className="p-4 text-sm text-ink-2">
        This version was rejected, so its terms cannot be approved.
      </p>
    );
  }

  return (
    <form onSubmit={submit} aria-labelledby="terms-heading" className="space-y-4 p-4">
      <div>
        <h2 id="terms-heading" className="text-base font-semibold">
          Terms
        </h2>
        <p className="text-sm text-ink-2">
          {document.kind === "amendment"
            ? "Enter only what this amendment changes. Leave everything else empty."
            : "Leave a term empty if the document does not state it."}
        </p>
      </div>
      <div className="space-y-3">
        {fields.map((field) => (
          <TermRow
            key={field}
            field={field}
            value={values[field] ?? ""}
            span={document.spans.find((span) => span.id === citations[field])}
            changed={source !== null && byHand.includes(field)}
            doubtful={
              source?.evidence[field]?.value_in_text === false &&
              !isChanged(source, { values, citations }, field)
            }
            error={problems.find((problem) => problem.field === field)?.message}
            onValue={(value) => {
              setValues({ ...values, [field]: value });
            }}
            onShow={onShow}
            onPick={() => {
              onPick({
                target: field,
                apply: (span) => {
                  setCitations((current) => ({ ...current, [field]: span.id }));
                },
              });
            }}
          />
        ))}
      </div>
      <FlagList
        flags={document.flags}
        reasons={dismissals}
        onReason={(flagId, reason) => {
          setDismissals({ ...dismissals, [flagId]: reason });
        }}
        onShow={onShow}
      />
      <TextAreaField
        label={needsReason ? "Reason for your entries" : "Comment (optional)"}
        value={rationale}
        required={needsReason}
        minLength={3}
        maxLength={2000}
        error={problems.find((problem) => problem.field === "rationale")?.message}
        hint={
          needsReason
            ? "Kept with the approval because you entered or changed a value by hand."
            : undefined
        }
        onChange={(event) => {
          setRationale(event.target.value);
        }}
      />
      <ErrorNotice error={review.error} />
      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="submit"
          tone="primary"
          busy={review.isPending}
          disabled={readOnly || unchanged || stated.length === 0 || uncited.length > 0}
        >
          {alreadyApproved ? "Approve changes" : "Approve terms"}
        </Button>
        <p role="status" className="text-sm text-ink-2">
          {unchanged && `Approved by ${source.reviewed_by ?? "a reviewer"}.`}
          {stated.length === 0 && "Enter or propose at least one term."}
          {uncited.length > 0 &&
            `${uncited.length} ${uncited.length === 1 ? "value needs" : "values need"} a citation.`}
        </p>
      </div>
    </form>
  );
}

interface TermRowProps {
  field: TermField;
  value: string;
  span: Span | undefined;
  changed: boolean;
  /** The proposed value cannot be seen in the paragraph proposed for it. */
  doubtful: boolean;
  error: string | undefined;
  onValue: (value: string) => void;
  onShow: (spanId: string) => void;
  onPick: () => void;
}

function TermRow({
  field,
  value,
  span,
  changed,
  doubtful,
  error,
  onValue,
  onShow,
  onPick,
}: TermRowProps) {
  const label = `${FIELD_LABELS[field]}${changed ? ", changed" : ""}`;
  const warning = doubtful && (
    <span className="flex gap-1.5 text-warn">
      <TriangleAlert aria-hidden className="mt-0.5 size-3 shrink-0" />
      The value does not appear in the cited paragraph. Check the value and the citation.
    </span>
  );
  return (
    <div>
      {field === "applicability" || field === "start_rule" ? (
        <SelectField
          label={label}
          value={value}
          error={error}
          hint={warning}
          onChange={(event) => {
            onValue(event.target.value);
          }}
        >
          <option value="">Not stated</option>
          {Object.entries(field === "applicability" ? APPLICABILITY_LABELS : START_RULE_LABELS).map(
            ([key, text]) => (
              <option key={key} value={key}>
                {text}
              </option>
            ),
          )}
        </SelectField>
      ) : (
        <TextField
          label={label}
          value={value}
          error={error}
          hint={warning}
          inputMode={/hours|rate/.test(field) ? "decimal" : "text"}
          placeholder="Not stated"
          onChange={(event) => {
            onValue(event.target.value);
          }}
        />
      )}
      {(value.trim() || span) && (
        <div className="mt-1 flex items-start gap-1 text-xs">
          {span ? (
            <button
              type="button"
              onClick={() => {
                onShow(span.id);
              }}
              className="flex min-w-0 flex-1 items-start gap-1.5 rounded-sm py-0.5 text-left text-ink-2 hover:text-ink"
            >
              <QuoteIcon aria-hidden className="mt-0.5 size-3 shrink-0 text-accent" />
              <span className="line-clamp-2">
                <span className="font-medium text-accent">{span.ref}</span> {span.text}
              </span>
            </button>
          ) : (
            <span className="flex-1 py-0.5 text-warn">No paragraph cited yet.</span>
          )}
          <button
            type="button"
            onClick={onPick}
            className="flex shrink-0 items-center gap-1 rounded-sm px-1.5 py-0.5 font-medium text-accent hover:bg-accent-soft"
          >
            <Crosshair aria-hidden className="size-3" />
            {span ? "Change" : "Cite"}
            <span className="sr-only"> evidence for {FIELD_LABELS[field]}</span>
          </button>
        </div>
      )}
    </div>
  );
}
