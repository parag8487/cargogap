import type { ReactNode } from "react";

import { cx } from "../../lib/cx";

/** The sample's figures. A browser test compares them with what the server calculates. */
const SIDES = [
  { label: "The shipowner charges the trader", before: 6, free: 36, charged: 174, usd: "145,000" },
  { label: "The trader charges the buyer", before: 36, free: 36, charged: 144, usd: "120,000" },
] as const;

/** The sample case in one picture, without a word of shipping language. */
export function WorkedExample() {
  return (
    <figure className="rounded-md border border-line bg-canvas p-5 sm:p-6">
      <figcaption className="font-semibold">
        The sample case: one delivery, nine days in port
      </figcaption>
      <div className="mt-5 space-y-5">
        {SIDES.map(({ label, before, free, charged, usd }) => (
          <div key={label}>
            <p className="flex flex-wrap items-baseline justify-between gap-x-4">
              <span className="text-ink-2">{label}</span>
              <span className="text-lg font-semibold">USD {usd}</span>
            </p>
            <div className="mt-1.5 flex h-8 gap-0.5 text-xs font-medium">
              <Part hours={before} className="hatch border border-line-strong bg-surface" />
              <Part hours={free} className="bg-accent-mid px-2">
                {free} h
              </Part>
              <Part hours={charged} className="bg-accent px-2 text-white">
                {charged} h charged
              </Part>
            </div>
          </div>
        ))}
      </div>
      <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
        <Key className="hatch border border-line-strong bg-surface">Clock not started</Key>
        <Key className="bg-accent-mid">Free time</Key>
        <Key className="bg-accent">Charged time</Key>
      </p>
      <div className="mt-5 border-t border-line-strong pt-4">
        <p className="flex flex-wrap items-baseline justify-between gap-x-4">
          <span className="font-semibold">Left for the trader to pay</span>
          <span className="border-b-2 border-bad-line text-figure font-semibold">USD 25,000</span>
        </p>
        <p className="mt-2 text-ink-2">
          Same daily rate, same free time. One sentence in the sale contract starts the
          buyer&rsquo;s clock 30 hours later.
        </p>
      </div>
    </figure>
  );
}

interface PartProps {
  hours: number;
  className: string;
  children?: ReactNode;
}

function Part({ hours, className, children }: PartProps) {
  return (
    <span
      style={{ flexGrow: hours }}
      className={cx(
        "flex basis-0 items-center overflow-hidden rounded-sm whitespace-nowrap",
        className,
      )}
    >
      {children}
    </span>
  );
}

function Key({ className, children }: { className: string; children: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <span aria-hidden className={cx("h-2.5 w-4 rounded-[2px]", className)} />
      {children}
    </span>
  );
}
