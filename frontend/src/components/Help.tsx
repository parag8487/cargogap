import { CircleQuestionMark } from "lucide-react";
import { useEffect, useId, useRef, type ToggleEvent } from "react";

import { cx } from "../lib/cx";
import { HELP, type HelpTopic } from "../lib/help";

const WIDTH = 288;
const MARGIN = 12;
/** Room that the longest explanation needs below its button. */
const ROOM = 220;

/** A question mark that explains the words beside it. */
export function Help({ topic, className }: { topic: HelpTopic; className?: string }) {
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const following = useRef<AbortController>(null);
  const { title, text } = HELP[topic];

  /** Keep the explanation beside its button, also while the page scrolls. */
  function place(panel: HTMLElement) {
    if (!button.current) return;
    const box = button.current.getBoundingClientRect();
    const width = Math.min(WIDTH, window.innerWidth - 2 * MARGIN);
    const below = window.innerHeight - box.bottom > ROOM;
    const left = Math.min(box.left - MARGIN, window.innerWidth - width - MARGIN);
    panel.style.width = `${width}px`;
    panel.style.left = `${Math.max(MARGIN, left)}px`;
    panel.style.top = below ? `${box.bottom + 4}px` : "auto";
    panel.style.bottom = below ? "auto" : `${window.innerHeight - box.top + 4}px`;
  }

  function toggle(event: ToggleEvent<HTMLDivElement>) {
    following.current?.abort();
    if (event.newState !== "open") return;
    const panel = event.currentTarget;
    const { signal } = (following.current = new AbortController());
    const follow = () => {
      place(panel);
    };
    follow();
    document.addEventListener("scroll", follow, { capture: true, passive: true, signal });
    window.addEventListener("resize", follow, { signal });
  }

  useEffect(() => () => following.current?.abort(), []);

  return (
    <>
      <button
        ref={button}
        type="button"
        popoverTarget={id}
        aria-label={`What is this: ${title}`}
        className={cx(
          "inline-grid size-6 shrink-0 place-items-center rounded-full align-middle text-ink-3 hover:bg-accent-soft hover:text-accent",
          className,
        )}
      >
        <CircleQuestionMark aria-hidden className="size-3.5" />
      </button>
      <div
        id={id}
        popover="auto"
        onBeforeToggle={toggle}
        className="inset-auto m-0 rounded-md border border-line-strong bg-surface px-3 py-2.5 text-left text-sm font-normal text-ink shadow-float"
      >
        <p className="font-semibold">{title}</p>
        <p className="mt-0.5 text-ink-2">{text}</p>
      </div>
    </>
  );
}
