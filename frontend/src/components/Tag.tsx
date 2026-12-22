import { Check, CircleDashed, X, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import type { DocumentStatus } from "../api/schema";
import { cx } from "../lib/cx";
import { STATUS_LABELS } from "../lib/labels";

type Tone = "neutral" | "accent" | "warn" | "bad";

const TONES: Record<Tone, string> = {
  neutral: "bg-sunken text-ink-2",
  accent: "bg-accent-soft text-accent-strong",
  warn: "bg-warn-soft text-warn",
  bad: "bg-bad-soft text-bad",
};

interface TagProps {
  tone?: Tone;
  icon?: LucideIcon;
  children: ReactNode;
}

export function Tag({ tone = "neutral", icon: Icon, children }: TagProps) {
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1 rounded-sm px-1.5 py-px text-xs font-medium whitespace-nowrap",
        TONES[tone],
      )}
    >
      {Icon && <Icon aria-hidden className="size-3" />}
      {children}
    </span>
  );
}

export function StatusTag({ status }: { status: DocumentStatus }) {
  const style = {
    accepted: { tone: "accent", icon: Check },
    draft: { tone: "warn", icon: CircleDashed },
    rejected: { tone: "neutral", icon: X },
  } as const;
  return (
    <Tag tone={style[status].tone} icon={style[status].icon}>
      {STATUS_LABELS[status]}
    </Tag>
  );
}
