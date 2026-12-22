import { FlagTriangleRight } from "lucide-react";

import type { Flag } from "../../api/schema";
import { TextField } from "../../components/fields";

interface FlagListProps {
  flags: Flag[];
  reasons: Record<string, string>;
  onReason: (flagId: string, reason: string) => void;
  onShow: (spanId: string) => void;
}

/** Clauses that block the calculation until the reviewer says why they do not apply. */
export function FlagList({ flags, reasons, onReason, onShow }: FlagListProps) {
  if (flags.length === 0) return null;
  return (
    <section aria-labelledby="flags-heading" className="rounded-sm border border-warn-line">
      <div className="bg-warn-soft px-3 py-2">
        <h3 id="flags-heading" className="text-sm font-semibold">
          Clauses to settle
        </h3>
        <p className="text-sm text-ink-2">
          Each open clause blocks the calculation. If one does not apply here, say why. Otherwise
          leave it and refer the case.
        </p>
      </div>
      <ul className="divide-y divide-line">
        {flags.map((flag) => (
          <li key={flag.id} className="space-y-2 px-3 py-2.5 text-sm">
            <p className="flex items-start gap-1.5">
              <FlagTriangleRight aria-hidden className="mt-0.5 size-3.5 shrink-0 text-warn" />
              <span className="min-w-0 flex-1">{flag.message}</span>
              {flag.span_id && (
                <button
                  type="button"
                  onClick={() => {
                    if (flag.span_id) onShow(flag.span_id);
                  }}
                  className="shrink-0 font-medium text-accent underline-offset-2 hover:underline"
                >
                  Find on page
                </button>
              )}
            </p>
            {flag.state === "open" ? (
              <TextField
                label="Why this does not apply"
                value={reasons[flag.id] ?? ""}
                maxLength={2000}
                onChange={(event) => {
                  onReason(flag.id, event.target.value);
                }}
              />
            ) : (
              <p className="text-ink-2">
                Cleared by {flag.resolved_by}: {flag.resolution}
              </p>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
