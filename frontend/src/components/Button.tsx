import { LoaderCircle, type LucideIcon } from "lucide-react";
import type { ButtonHTMLAttributes } from "react";

import { cx } from "../lib/cx";

type Tone = "primary" | "secondary" | "quiet" | "danger" | "onBar" | "onBarQuiet";

const TONES: Record<Tone, string> = {
  primary:
    "bg-accent text-white hover:bg-accent-strong active:bg-accent-strong disabled:bg-sunken disabled:text-ink-3",
  secondary:
    "border border-line-strong bg-surface text-ink hover:border-ink-3 hover:bg-canvas active:bg-sunken disabled:border-line disabled:text-ink-3 disabled:hover:bg-surface",
  quiet:
    "text-accent hover:bg-accent-soft active:bg-accent-mid disabled:text-ink-3 disabled:hover:bg-transparent",
  danger:
    "border border-bad-line bg-surface text-bad hover:bg-bad-soft active:bg-bad-soft disabled:border-line disabled:text-ink-3",
  onBar:
    "border border-bar-line text-white hover:bg-bar-line active:bg-bar-line disabled:text-bar-ink focus-visible:outline-white",
  onBarQuiet:
    "text-bar-ink hover:bg-bar-line hover:text-white active:bg-bar-line focus-visible:outline-white",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  tone?: Tone;
  icon?: LucideIcon;
  busy?: boolean;
}

export function Button({
  tone = "secondary",
  icon: Icon,
  busy = false,
  disabled,
  className,
  children,
  onClick,
  ...rest
}: ButtonProps) {
  return (
    <button
      type="button"
      disabled={disabled}
      // Not "disabled" while busy, because that would drop keyboard focus.
      aria-disabled={busy || undefined}
      aria-busy={busy}
      onClick={(event) => {
        if (busy) event.preventDefault();
        else onClick?.(event);
      }}
      className={cx(
        "inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-sm px-3 text-sm font-medium whitespace-nowrap transition-colors duration-100 disabled:cursor-not-allowed aria-busy:cursor-progress",
        TONES[tone],
        className,
      )}
      {...rest}
    >
      {busy ? (
        <LoaderCircle aria-hidden className="size-3.5 animate-spin" />
      ) : (
        Icon && <Icon aria-hidden className="size-3.5" />
      )}
      {children}
    </button>
  );
}
