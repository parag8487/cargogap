import { ArrowRight, Calculator } from "lucide-react";
import type { ReactNode } from "react";

import { useCalculate } from "../../api/queries";
import type { Blocker, CaseDetail, Scenario } from "../../api/schema";
import { Button } from "../../components/Button";
import { Help } from "../../components/Help";
import { ErrorNotice, Notice } from "../../components/Notice";
import { cx } from "../../lib/cx";
import { formatAmount, formatMoment, isZero } from "../../lib/format";
import type { HelpTopic } from "../../lib/help";
import { ROLE_LABELS } from "../../lib/labels";

export interface ActiveScenario {
  result: Scenario | undefined;
  error: Error | null;
  /** The figures shown do not answer the latest edit yet. */
  pending: boolean;
}

interface CaseBandProps {
  detail: CaseDetail;
  scenario: ActiveScenario | null;
  readOnly: boolean;
  onResolve: (blocker: Blocker) => void;
}

export function CaseBand({ detail, scenario, readOnly, onResolve }: CaseBandProps) {
  const { assessment, readiness } = detail;
  const calculate = useCalculate(detail.id);
  const stale = assessment?.stale_at != null;
  // Until the first answer arrives, the confirmed result stays in place instead of a blank.
  const shown = scenario ? (scenario.result ?? (scenario.pending ? assessment : null)) : assessment;
  const blockers = scenario ? (scenario.result?.blockers ?? []) : readiness.blockers;
  const needsCalculation = !scenario && readiness.ready && (!assessment || stale);

  const run = () => {
    calculate.mutate({ expected_revision: detail.revision, key: crypto.randomUUID() });
  };

  return (
    <section
      aria-label="Case overview"
      className={cx("border-b bg-surface", scenario ? "border-accent" : "border-line")}
    >
      <div className="flex flex-wrap items-stretch gap-x-8 gap-y-4 px-4 py-3">
        <div className="min-w-0 basis-52 wrap-anywhere">
          <h1 className="text-lg font-semibold">{detail.cargo_ref}</h1>
          <p className="text-sm text-ink-2">
            {detail.commodity}, {detail.vessel}
          </p>
          <p className="text-sm text-ink-2">Discharge at {detail.discharge_port}</p>
        </div>
        <Statement
          outgoing={shown?.outgoing_amount ?? null}
          incoming={shown?.incoming_amount ?? null}
          exposure={shown?.uncovered_exposure ?? null}
          signed={shown?.signed_difference ?? null}
          noRecovery={shown?.trace.legs.some(
            (leg) => leg.role === "sale" && leg.applicability === "not_applicable",
          )}
          reason={scenario || !stale ? shown?.trace.reason : null}
          dimmed={scenario ? scenario.pending : stale}
          note={<StatementNote detail={detail} scenario={scenario} />}
        />
      </div>
      <div className="space-y-2 px-4 pb-3 empty:hidden">
        <ErrorNotice error={scenario?.error ?? calculate.error} />
        {blockers.length > 0 && (
          <BlockerList
            blockers={blockers}
            scenario={scenario !== null}
            onResolve={scenario ? null : onResolve}
          />
        )}
        {needsCalculation && (
          <Notice
            tone={stale ? "warn" : "info"}
            title={stale ? "This result is out of date" : "Ready to calculate"}
            action={
              <Button
                tone="primary"
                icon={Calculator}
                busy={calculate.isPending}
                disabled={readOnly}
                onClick={run}
              >
                {stale ? "Recalculate" : "Calculate"}
              </Button>
            }
          >
            <p className="text-ink-2">
              {stale
                ? `${assessment.stale_reason ?? "An input changed"}. The earlier result stays in the history.`
                : "Every required term and event has been reviewed."}
            </p>
          </Notice>
        )}
      </div>
    </section>
  );
}

interface StatementProps {
  outgoing: string | null;
  incoming: string | null;
  exposure: string | null;
  signed: string | null;
  /** The sale gives no recovery at all, which is not the same as having no figure. */
  noRecovery: boolean | undefined;
  /** Why the two sides differ, in one sentence. */
  reason: string | null | undefined;
  dimmed: boolean;
  note: ReactNode;
}

/** The three figures as the subtraction they are. */
function Statement({
  outgoing,
  incoming,
  exposure,
  signed,
  noRecovery,
  reason,
  dimmed,
  note,
}: StatementProps) {
  const surplus = signed?.startsWith("-") === true;
  return (
    <div className="min-w-0 flex-1 basis-96 max-sm:basis-full">
      <div data-tour="figures" className="scroll-mt-4 lg:ml-auto lg:w-fit">
        <dl
          aria-live="polite"
          className={cx(
            "flex flex-wrap items-end gap-x-5 gap-y-2 lg:justify-end",
            dimmed && "text-ink-3",
          )}
        >
          <Figure
            label="Charter demurrage owed"
            meaning="paid to the shipowner"
            help="owed"
            amount={outgoing}
          />
          <Operator>−</Operator>
          <Figure
            label="Recoverable under the sale"
            meaning="paid back by the buyer"
            help="recoverable"
            amount={incoming}
            absent={noRecovery ? "None" : undefined}
          />
          <Operator>=</Operator>
          <Figure
            label="Potential uncovered exposure"
            meaning="left with the trader"
            help="exposure"
            amount={exposure}
            emphasis={!dimmed && exposure !== null && !isZero(exposure)}
            main
          />
        </dl>
        {reason && !dimmed && <p className="mt-2 font-medium lg:text-right">{reason}</p>}
        <p className="mt-1 text-xs text-ink-3 lg:text-right">
          {note}
          {surplus && ` Signed difference USD ${formatAmount(signed)}, so no exposure is shown.`}
        </p>
      </div>
    </div>
  );
}

interface FigureProps {
  label: string;
  /** The label again, for readers who do not know shipping. */
  meaning: string;
  help: HelpTopic;
  amount: string | null;
  absent?: string | undefined;
  emphasis?: boolean;
  main?: boolean;
}

function Figure({
  label,
  meaning,
  help,
  amount,
  absent,
  emphasis = false,
  main = false,
}: FigureProps) {
  return (
    // On a phone the figures line up under each other, like the bill they are.
    <div className="max-sm:flex max-sm:w-full max-sm:flex-wrap max-sm:items-end max-sm:justify-between">
      <dt className="text-xs text-ink-2">
        <span className="flex items-center">
          <span>{label}</span>
          <Help topic={help} />
        </span>
        <span className="block text-ink-3">{meaning}</span>
      </dt>
      <dd
        className={cx(
          "w-fit border-b-2 text-figure whitespace-nowrap",
          main ? "font-semibold" : "font-medium",
          emphasis ? "border-bad-line" : "border-transparent",
        )}
      >
        {amount === null ? (
          <span className="text-ink-3">{absent ?? "No figure"}</span>
        ) : (
          <>
            <span className="mr-1 text-sm font-normal text-ink-3">USD</span>
            {formatAmount(amount)}
          </>
        )}
      </dd>
    </div>
  );
}

function Operator({ children }: { children: string }) {
  return (
    <span aria-hidden className="pb-1 text-xl text-ink-3 max-sm:hidden">
      {children}
    </span>
  );
}

function StatementNote({
  detail,
  scenario,
}: {
  detail: CaseDetail;
  scenario: ActiveScenario | null;
}) {
  if (scenario) {
    const baseline = scenario.result?.baseline_exposure;
    return (
      <span className="font-medium text-accent-strong">
        What-if, not saved.
        {scenario.pending
          ? " Recalculating."
          : baseline != null && ` Confirmed events give USD ${formatAmount(baseline)}.`}
      </span>
    );
  }
  const { assessment } = detail;
  if (!assessment) return <>No result has been calculated.</>;
  if (assessment.stale_at !== null) {
    return (
      <>
        <span className="font-medium text-warn">Result {assessment.run_no} is out of date.</span> It
        was calculated {formatMoment(assessment.created_at)} by rules {assessment.rule_version}.
      </>
    );
  }
  return (
    <>
      Result {assessment.run_no}, calculated {formatMoment(assessment.created_at)} by rules{" "}
      {assessment.rule_version}. Conditional on the reviewed terms.
    </>
  );
}

interface BlockerListProps {
  blockers: Blocker[];
  scenario: boolean;
  onResolve: ((blocker: Blocker) => void) | null;
}

function BlockerList({ blockers, scenario, onResolve }: BlockerListProps) {
  // Two clauses of one document can raise the same words. Reading them twice helps nobody.
  const lines = new Map(
    blockers.map((blocker) => [
      `${blocker.role ?? ""} ${blocker.message} ${blocker.remedy}`,
      blocker,
    ]),
  );
  return (
    <Notice
      tone="warn"
      title={
        scenario
          ? "This scenario cannot be calculated"
          : `No definitive figure until ${lines.size === 1 ? "this is" : `these ${lines.size} points are`} settled`
      }
    >
      <ul className="mt-1 divide-y divide-warn-line/40">
        {[...lines].map(([line, blocker]) => (
          <li key={line} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-1">
            <p className="min-w-0 flex-1 basis-72">
              {blocker.message} <span className="text-ink-2">{blocker.remedy}</span>
            </p>
            {onResolve && (
              <Button
                tone="quiet"
                className="-my-1"
                onClick={() => {
                  onResolve(blocker);
                }}
              >
                Open
                <span className="sr-only">
                  {" "}
                  {blocker.role ? ROLE_LABELS[blocker.role] : "port events"}
                </span>
                <ArrowRight aria-hidden className="size-3.5" />
              </Button>
            )}
          </li>
        ))}
      </ul>
    </Notice>
  );
}
