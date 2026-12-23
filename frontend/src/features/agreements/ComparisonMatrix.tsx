import { EqualNot } from "lucide-react";
import { useSyncExternalStore, type ReactNode } from "react";

import type { Agreement, Applicability, Role, TermField } from "../../api/schema";
import { Help } from "../../components/Help";
import { cx } from "../../lib/cx";
import { formatHours, formatRate } from "../../lib/format";
import type { HelpTopic } from "../../lib/help";
import { APPLICABILITY_LABELS, ORIGIN_LABELS, ROLE_LABELS } from "../../lib/labels";
import {
  competingVersions,
  describeStartRule,
  mismatchedRows,
  summarise,
  type ComparedRow,
} from "./comparison";
import type { Selection } from "./EvidencePanel";

interface MatrixRow {
  key: string;
  help: HelpTopic;
  label: string;
  field: TermField;
  compared?: ComparedRow;
  /** Rows that only mean something when demurrage applies under the agreement. */
  conditional?: boolean;
  render: (agreement: Agreement) => ReactNode;
}

const ROWS: MatrixRow[] = [
  {
    key: "applicability",
    help: "applicability",
    label: "Discharge demurrage",
    field: "applicability",
    render: ({ operative }) => {
      const value = operative.applicability?.value;
      return value && value in APPLICABILITY_LABELS
        ? APPLICABILITY_LABELS[value as Applicability]
        : null;
    },
  },
  {
    key: "rate",
    help: "rate",
    label: "Rate",
    field: "daily_rate",
    compared: "rate",
    conditional: true,
    render: ({ operative }) =>
      operative.daily_rate && operative.currency
        ? `${operative.currency.value} ${formatRate(operative.daily_rate.value)} per day`
        : null,
  },
  {
    key: "time",
    help: "time",
    label: "Allowed time",
    field: "allowed_hours",
    compared: "time",
    conditional: true,
    render: ({ operative }) =>
      operative.allowed_hours ? formatHours(operative.allowed_hours.value) : null,
  },
  {
    key: "start",
    help: "start",
    label: "Clock starts at",
    field: "start_rule",
    compared: "start",
    conditional: true,
    render: ({ operative }) => {
      const lines = describeStartRule(operative);
      return lines.length > 0
        ? lines.map((line) => (
            <span key={line} className="block">
              {line}
            </span>
          ))
        : null;
    },
  },
];

interface ComparisonMatrixProps {
  agreements: Agreement[];
  selection: Selection | null;
  onSelect: (selection: Selection) => void;
}

/** The two sides being compared sit next to each other, with the excluded leg last. */
const COLUMNS: Role[] = ["charter", "sale", "purchase"];

export function ComparisonMatrix(props: ComparisonMatrixProps) {
  const { selection, onSelect } = props;
  const wide = useSyncExternalStore(onWidthChange, isWide);
  const agreements = COLUMNS.flatMap(
    (role) => props.agreements.find((item) => item.role === role) ?? [],
  );
  const charter = agreements.find((item) => item.role === "charter");
  const sale = agreements.find((item) => item.role === "sale");
  const mismatches = charter && sale ? mismatchedRows(charter, sale) : new Set<ComparedRow>();

  return (
    <section aria-labelledby="matrix-heading" data-tour="matrix" className="scroll-mt-4 px-4 py-4">
      <h2 id="matrix-heading" className="text-base font-semibold">
        What each agreement says
      </h2>
      <p className="text-sm text-ink-2">{charter && sale && summarise(charter, sale)}</p>
      <div className="relative mt-3 overflow-x-auto">
        <table className="w-full table-fixed border-collapse text-sm sm:min-w-xl">
          <thead>
            <tr className="border-b border-line-strong text-left align-bottom">
              <th scope="col" className="w-44 py-2 pr-3 font-medium text-ink-2 max-sm:hidden">
                Term
              </th>
              {agreements.map((agreement) => (
                <th
                  key={agreement.role}
                  scope="col"
                  className="px-2.5 py-2 font-semibold max-sm:px-1.5 max-sm:text-xs"
                >
                  {ROLE_LABELS[agreement.role]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ROWS.map((row) => (
              <Row
                key={row.key}
                label={row.label}
                help={row.help}
                columns={wide ? null : agreements.length}
              >
                {agreements.map((agreement) => (
                  <TermCell
                    key={agreement.role}
                    row={row}
                    agreement={agreement}
                    mismatch={
                      row.compared !== undefined &&
                      agreement.role !== "purchase" &&
                      mismatches.has(row.compared)
                    }
                    selected={selection?.role === agreement.role && selection.field === row.field}
                    onSelect={onSelect}
                  />
                ))}
              </Row>
            ))}
            <Row label="Version in force" help="version" columns={wide ? null : agreements.length}>
              {agreements.map((agreement) => (
                <td key={agreement.role} className="px-2.5 py-2 max-sm:px-1.5">
                  <VersionsInForce agreement={agreement} />
                </td>
              ))}
            </Row>
            <Row label="Evidence" help="cited" columns={wide ? null : agreements.length}>
              {agreements.map((agreement) => (
                <td key={agreement.role} className="px-2.5 py-2 max-sm:px-1.5">
                  <EvidenceStatus agreement={agreement} />
                </td>
              ))}
            </Row>
          </tbody>
        </table>
      </div>
    </section>
  );
}

interface RowProps {
  label: string;
  help: HelpTopic;
  /** How many agreements the label spans when it sits above them, on a phone. */
  columns: number | null;
  children: ReactNode;
}

/** On a phone the label sits above its row, which leaves the full width to the agreements. */
function Row({ label, help, columns, children }: RowProps) {
  const name = (
    <span className="flex items-center gap-0.5">
      {label}
      <Help topic={help} className="sm:-my-0.5" />
    </span>
  );
  return (
    <>
      {columns !== null && (
        <tr>
          <th
            scope="colgroup"
            colSpan={columns}
            className="px-1.5 pt-2 text-left font-normal text-ink-2"
          >
            {name}
          </th>
        </tr>
      )}
      <tr className="border-b border-line align-top last:border-0">
        {columns === null && (
          <th scope="row" className="py-2 pr-3 text-left font-normal text-ink-2">
            {name}
          </th>
        )}
        {children}
      </tr>
    </>
  );
}

const isWide = () => window.innerWidth >= 640;

function onWidthChange(listener: () => void) {
  window.addEventListener("resize", listener);
  return () => {
    window.removeEventListener("resize", listener);
  };
}

interface TermCellProps {
  row: MatrixRow;
  agreement: Agreement;
  mismatch: boolean;
  selected: boolean;
  onSelect: (selection: { role: Role; field: TermField }) => void;
}

function TermCell({ row, agreement, mismatch, selected, onSelect }: TermCellProps) {
  const applies = agreement.operative.applicability?.value;
  if (row.conditional && applies === "not_applicable") {
    return (
      <td className="px-2.5 py-2 text-ink-3 max-sm:px-1.5">
        <span aria-hidden>–</span>
        <span className="sr-only">Not relevant, demurrage does not apply</span>
      </td>
    );
  }
  const value = row.render(agreement);
  if (value === null) {
    return (
      <td className="px-2.5 py-2 text-warn max-sm:px-1.5">
        {competingVersions(agreement).length > 0 ? "Versions conflict" : "Not reviewed"}
      </td>
    );
  }
  const evidence = agreement.operative[row.field]?.evidence;

  return (
    <td className={cx("h-px p-0", mismatch && "bg-bad-soft")}>
      <button
        type="button"
        aria-pressed={selected}
        onClick={() => {
          onSelect({ role: agreement.role, field: row.field });
        }}
        className={cx(
          "flex h-full w-full flex-wrap content-start items-baseline gap-x-2.5 border-l-2 px-2 py-2 text-left max-sm:px-1 -outline-offset-2 transition-colors duration-100",
          mismatch ? "border-bad" : "border-transparent",
          selected ? "ring-2 ring-accent ring-inset" : !mismatch && "hover:bg-sunken",
        )}
      >
        <span className="font-medium">{value}</span>
        {evidence && <span className="text-xs text-accent">{evidence.ref}</span>}
        {mismatch && (
          <span className="flex basis-full items-center gap-1 text-xs font-medium text-bad">
            <EqualNot aria-hidden className="size-3" />
            Differs
          </span>
        )}
      </button>
    </td>
  );
}

function VersionsInForce({ agreement }: { agreement: Agreement }) {
  const competing = competingVersions(agreement);
  const inForce = agreement.documents.filter((document) => document.operative);
  const waiting = agreement.documents.filter((document) => document.status === "draft");
  return (
    <>
      {competing.length > 0 && <p className="text-warn">Several accepted versions conflict</p>}
      {inForce.length === 0 && competing.length === 0 && <p className="text-warn">None accepted</p>}
      {(competing.length > 0 ? competing : inForce).map((document) => (
        <p key={document.id} className="font-medium">
          {document.label}
        </p>
      ))}
      {waiting.map((document) => (
        <p key={document.id} className="text-xs text-warn">
          {document.label}: not accepted
        </p>
      ))}
    </>
  );
}

function EvidenceStatus({ agreement }: { agreement: Agreement }) {
  const terms = Object.values(agreement.operative);
  if (terms.length === 0) {
    return (
      <p className="text-warn">
        {competingVersions(agreement).length > 0 ? "Versions conflict" : "No reviewed terms"}
      </p>
    );
  }
  const cited = terms.filter((term) => term.evidence !== null);
  const origins = new Set(cited.map((term) => term.evidence?.origin));
  const [only] = origins;
  return (
    <>
      <p>
        {cited.length} of {terms.length} terms cited
      </p>
      <p className="text-xs text-ink-3">
        {origins.size === 1 && only ? ORIGIN_LABELS[only] : "Several sources, all reviewed"}
      </p>
    </>
  );
}
