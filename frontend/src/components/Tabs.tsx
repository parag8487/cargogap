import { useId, type KeyboardEvent, type ReactNode } from "react";

import { cx } from "../lib/cx";

export interface TabItem<Key extends string> {
  key: Key;
  label: string;
  /** Shown after the label, for example a count of open items. */
  badge?: ReactNode;
}

interface TabsProps<Key extends string> {
  label: string;
  items: TabItem<Key>[];
  active: Key;
  onChange: (key: Key) => void;
  children: ReactNode;
  className?: string;
  panelClassName?: string;
  /** The name under which the tour finds these tabs. */
  tour?: string;
}

export function Tabs<Key extends string>({
  label,
  items,
  active,
  onChange,
  children,
  className,
  panelClassName,
  tour,
}: TabsProps<Key>) {
  const id = useId();

  function move(event: KeyboardEvent<HTMLDivElement>) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const index = items.findIndex((item) => item.key === active);
    const next = items[(index + step + items.length) % items.length];
    if (!next) return;
    onChange(next.key);
    document.getElementById(`${id}-${next.key}`)?.focus();
  }

  return (
    <div className={className} data-tour={tour}>
      <div
        role="tablist"
        aria-label={label}
        tabIndex={-1}
        onKeyDown={move}
        className="flex gap-5 border-b border-line px-4"
      >
        {items.map((item) => {
          const selected = item.key === active;
          return (
            <button
              key={item.key}
              id={`${id}-${item.key}`}
              type="button"
              role="tab"
              aria-selected={selected}
              aria-controls={`${id}-panel`}
              tabIndex={selected ? 0 : -1}
              onClick={() => {
                onChange(item.key);
              }}
              className={cx(
                "-mb-px flex h-10 items-center gap-1.5 border-b-2 text-sm font-medium whitespace-nowrap",
                selected
                  ? "border-accent text-ink"
                  : "border-transparent text-ink-2 hover:border-line-strong hover:text-ink",
              )}
            >
              {item.label}
              {item.badge}
            </button>
          );
        })}
      </div>
      <div
        id={`${id}-panel`}
        role="tabpanel"
        aria-labelledby={`${id}-${active}`}
        className={panelClassName}
      >
        {children}
      </div>
    </div>
  );
}
