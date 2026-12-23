import { useQueryClient } from "@tanstack/react-query";
import { Sparkle } from "lucide-react";
import { useEffect, useState, type SubmitEvent } from "react";

import { decisionDraftKey, useDecide, useExplain, useOpenedRevision } from "../../api/queries";
import type { Assessment, Capabilities, CaseDetail, ReviewStatus } from "../../api/schema";
import { Button } from "../../components/Button";
import { TextAreaField } from "../../components/fields";
import { ErrorNotice } from "../../components/Notice";
import { cx } from "../../lib/cx";
import { formatMoment, isZero } from "../../lib/format";
import { REVIEW_LABELS } from "../../lib/labels";

const OPTIONS: { value: Exclude<ReviewStatus, "open">; label: string; detail: string }[] = [
  {
    value: "risk_accepted",
    label: "Accept the modeled exposure",
    detail: "Proceed knowing this amount may not be recovered.",
  },
  {
    value: "clarification_requested",
    label: "Ask for clarification",
    detail: "A term, event or document is missing or unclear.",
  },
  {
    value: "referred_contracts",
    label: "Refer to contracts",
    detail: "The mismatch should be negotiated or amended.",
  },
  {
    value: "referred_claims",
    label: "Refer to claims",
    detail: "The demurrage position needs a claims view.",
  },
];

interface DecisionPanelProps {
  detail: CaseDetail;
  capabilities: Capabilities;
  scenarioActive: boolean;
}

export function DecisionPanel({ detail, capabilities, scenarioActive }: DecisionPanelProps) {
  const current = detail.assessment?.stale_at === null ? detail.assessment : null;
  return (
    <div className="space-y-5">
      <section aria-labelledby="explanation-heading">
        <h2 id="explanation-heading" className="text-base font-semibold">
          {current ? explanationTitle(current) : "Why there is a difference"}
        </h2>
        {current ? (
          <>
            <div className="mt-1 space-y-2 text-sm">
              {current.trace.explanation.map((line) => (
                <p key={line}>{line}</p>
              ))}
            </div>
            <details className="mt-2 text-sm">
              <summary className="w-fit text-ink-2">What the calculation leaves out</summary>
              <ul className="mt-1 list-disc space-y-1 pl-5 text-ink-2">
                {current.trace.limitations.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </details>
            <ModelNarrative caseId={detail.id} capabilities={capabilities} />
          </>
        ) : (
          <p className="mt-1 text-sm text-ink-2">
            There is no current result to explain. You can still ask for clarification or refer the
            case.
          </p>
        )}
      </section>
      <DecisionForm
        detail={detail}
        assessmentId={current?.id ?? null}
        readOnly={capabilities.read_only}
        scenarioActive={scenarioActive}
      />
      {detail.decisions.length > 0 && (
        <section aria-labelledby="decisions-heading">
          <h2 id="decisions-heading" className="text-base font-semibold">
            Recorded decisions
          </h2>
          <ul className="mt-1 divide-y divide-line text-sm">
            {detail.decisions.map((decision) => (
              <li key={decision.id} className="py-2">
                <p className="font-medium">{REVIEW_LABELS[decision.disposition]}</p>
                <p>{decision.rationale}</p>
                <p className="text-xs text-ink-3">
                  {decision.decided_by}, {formatMoment(decision.created_at)}
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

interface DecisionFormProps {
  detail: CaseDetail;
  assessmentId: string | null;
  readOnly: boolean;
  scenarioActive: boolean;
}

function explanationTitle({ uncovered_exposure, signed_difference }: Assessment): string {
  if (!isZero(uncovered_exposure)) return "Why there is a difference";
  return isZero(signed_difference) ? "Why there is no difference" : "Why nothing is uncovered";
}

/** What was typed and the revision it was written against, kept while the panel shows other tabs. */
interface DecisionDraft {
  disposition: string;
  rationale: string;
  revision: number;
}

function DecisionForm({ detail, assessmentId, readOnly, scenarioActive }: DecisionFormProps) {
  const decide = useDecide(detail.id);
  const cache = useQueryClient();
  const [draft] = useState(() => cache.getQueryData<DecisionDraft>(decisionDraftKey(detail.id)));
  const [disposition, setDisposition] = useState(draft?.disposition ?? "");
  const [rationale, setRationale] = useState(draft?.rationale ?? "");
  const revision = useOpenedRevision(detail, draft?.revision);
  useEffect(() => {
    const queryKey = decisionDraftKey(detail.id);
    if (disposition || rationale) {
      cache.setQueryData<DecisionDraft>(queryKey, {
        disposition,
        rationale,
        revision: revision.opened,
      });
    } else {
      cache.removeQueries({ queryKey });
    }
  }, [cache, detail.id, disposition, rationale, revision.opened]);
  const blocked = readOnly
    ? "This sample is read-only."
    : scenarioActive
      ? "Turn off What-if first. Decisions apply to the confirmed result."
      : null;

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    decide.mutate(
      {
        expected_revision: revision.expected(),
        assessment_id: assessmentId,
        disposition,
        rationale: rationale.trim(),
      },
      {
        onSuccess: () => {
          setDisposition("");
          setRationale("");
        },
        onError: revision.onError,
      },
    );
  }

  return (
    <form onSubmit={submit} aria-labelledby="decide-heading" className="space-y-3">
      <div>
        <h2 id="decide-heading" className="text-base font-semibold">
          Record a decision
        </h2>
        <p className="text-sm text-ink-2">
          Stored with this case only. Nobody is notified and nothing is paid.
        </p>
      </div>
      <fieldset disabled={blocked !== null} className="space-y-1">
        <legend className="sr-only">Decision</legend>
        {OPTIONS.map((option) => {
          const unavailable = option.value === "risk_accepted" && assessmentId === null;
          return (
            <label
              key={option.value}
              className={cx(
                "flex gap-2.5 rounded-sm border px-2.5 py-2 text-sm",
                disposition === option.value
                  ? "border-accent bg-accent-soft"
                  : "border-line hover:border-line-strong",
                (unavailable || blocked !== null) && "text-ink-3",
              )}
            >
              <input
                type="radio"
                name="disposition"
                value={option.value}
                checked={disposition === option.value}
                disabled={unavailable}
                required
                onChange={() => {
                  setDisposition(option.value);
                }}
                className="mt-0.5 size-4 shrink-0 accent-accent"
              />
              <span>
                <span className="block font-medium">{option.label}</span>
                <span className={cx("block", !unavailable && blocked === null && "text-ink-2")}>
                  {unavailable ? "Needs a current result." : option.detail}
                </span>
              </span>
            </label>
          );
        })}
      </fieldset>
      <TextAreaField
        label="Reason"
        value={rationale}
        minLength={3}
        maxLength={2000}
        required
        disabled={blocked !== null}
        onChange={(event) => {
          setRationale(event.target.value);
        }}
      />
      <ErrorNotice error={decide.error} />
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" tone="primary" busy={decide.isPending} disabled={blocked !== null}>
          Record decision
        </Button>
        <p role="status" className="text-sm font-medium text-accent-strong empty:hidden">
          {decide.isSuccess && !disposition && "Decision recorded."}
        </p>
        {blocked && <p className="min-w-0 flex-1 text-sm text-ink-2">{blocked}</p>}
      </div>
    </form>
  );
}

function ModelNarrative({ caseId, capabilities }: { caseId: string; capabilities: Capabilities }) {
  const explain = useExplain(caseId);
  if (!capabilities.live_extraction || capabilities.read_only) return null;
  return (
    <div className="mt-3 space-y-2">
      <Button
        icon={Sparkle}
        busy={explain.isPending}
        onClick={() => {
          explain.mutate();
        }}
      >
        Ask the explainer agent
      </Button>
      <p className="text-xs text-ink-3">
        It describes the result in its own words, using {capabilities.model_name}.
      </p>
      <ErrorNotice error={explain.error} />
      {explain.data && (
        <div className="space-y-2 border-l-2 border-line pl-3 text-sm">
          {explain.data.paragraphs.map((paragraph) => (
            <p key={paragraph}>{paragraph}</p>
          ))}
          <p className="text-xs text-ink-3">
            Written by {explain.data.model_name} in {(explain.data.elapsed_ms / 1000).toFixed(1)} s.
            Every amount was checked against the calculation. The wording was not.
          </p>
        </div>
      )}
    </div>
  );
}
