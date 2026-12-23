import { CircleAlert, Info, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { ApiError } from "../api/client";
import { cx } from "../lib/cx";
import { fieldLabel } from "../lib/labels";

type Tone = "info" | "warn" | "bad";

const STYLES = {
  info: { box: "border-line bg-sunken text-ink", icon: Info, tint: "text-ink-3" },
  warn: { box: "border-warn-line bg-warn-soft text-ink", icon: TriangleAlert, tint: "text-warn" },
  bad: { box: "border-bad-line bg-bad-soft text-ink", icon: CircleAlert, tint: "text-bad" },
} as const;

interface NoticeProps {
  tone: Tone;
  title?: string;
  children?: ReactNode;
  action?: ReactNode;
  className?: string;
}

export function Notice({ tone, title, children, action, className }: NoticeProps) {
  const { box, icon: Icon, tint } = STYLES[tone];
  return (
    <div
      role={tone === "bad" ? "alert" : "status"}
      className={cx("flex gap-2.5 rounded-sm border px-3 py-2 text-sm", box, className)}
    >
      <Icon aria-hidden className={cx("mt-0.5 size-4 shrink-0", tint)} />
      <div className="min-w-0 flex-1">
        {title && <p className="font-medium">{title}</p>}
        {children}
      </div>
      {action && <div className="shrink-0 self-center">{action}</div>}
    </div>
  );
}

/** Used-up allowances. Nothing is broken, so they are not shown as errors. */
const LIMIT_TITLES: Partial<Record<string, string>> = {
  model_rate_limited: "API key limit reached",
  extraction_limit: "Hourly model limit reached",
};

/** Show a failed request, including which fields to fix. */
export function ErrorNotice({ error, action }: { error: Error | null; action?: ReactNode }) {
  if (!error) return null;
  const limit = error instanceof ApiError ? LIMIT_TITLES[error.code] : undefined;
  if (limit) {
    return (
      <Notice tone="warn" title={limit} action={action}>
        <p className="text-ink-2">{error.message}</p>
      </Notice>
    );
  }
  const fields = error instanceof ApiError ? error.fields : [];
  return (
    <Notice tone="bad" title={error.message} action={action}>
      {fields.length > 0 && (
        <ul className="mt-0.5 text-ink-2">
          {fields.map((problem) => (
            <li key={`${problem.field}-${problem.message}`}>
              {fieldLabel(problem.field)}: {problem.message}
            </li>
          ))}
        </ul>
      )}
    </Notice>
  );
}
