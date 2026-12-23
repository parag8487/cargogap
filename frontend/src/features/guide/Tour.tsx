import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";

import { Button } from "../../components/Button";

export interface TourStep {
  /** The `data-tour` name of the part to point at. */
  target: string;
  title: string;
  text: string;
  /** Bring that part on the screen, for example by opening its tab. */
  show?: () => void;
}

interface TourProps {
  steps: TourStep[];
  onClose: () => void;
}

const GAP = 12;
const PADDING = 4;
const PHONE = 640;

/** A short walk through the real screen, one part at a time. It can be left at every step. */
export function Tour({ steps, onClose }: TourProps) {
  const [index, setIndex] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);
  const spot = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLDivElement>(null);
  const id = useId();
  const step = steps[index];
  const last = index === steps.length - 1;

  function go(next: number) {
    const target = steps[next];
    if (!target) return;
    target.show?.();
    setIndex(next);
  }

  useLayoutEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => {
      element?.close();
    };
  }, []);

  useLayoutEffect(() => {
    dialog.current?.querySelector<HTMLElement>("[data-next]")?.focus({ preventScroll: true });
    const target = document.querySelector<HTMLElement>(`[data-tour="${step?.target ?? ""}"]`);
    target?.scrollIntoView({ block: window.innerWidth < PHONE ? "start" : "nearest" });
    const follow = () => {
      place(target, spot.current, card.current);
    };
    follow();
    // The page can still grow, for example when a contract page arrives.
    const observer = new ResizeObserver(follow);
    observer.observe(document.body);
    if (target) observer.observe(target);
    window.addEventListener("scroll", follow, { capture: true, passive: true });
    window.addEventListener("resize", follow);
    return () => {
      observer.disconnect();
      window.removeEventListener("scroll", follow, { capture: true });
      window.removeEventListener("resize", follow);
    };
  }, [step?.target]);

  useEffect(() => {
    const move = (event: KeyboardEvent) => {
      if (event.key === "ArrowRight") go(index + 1);
      if (event.key === "ArrowLeft") go(index - 1);
    };
    document.addEventListener("keydown", move);
    return () => {
      document.removeEventListener("keydown", move);
    };
  });

  if (!step) return null;
  return (
    <dialog
      ref={dialog}
      aria-labelledby={`${id}-title`}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      className="fixed inset-0 m-0 h-full max-h-none w-full max-w-none bg-transparent text-ink backdrop:bg-transparent"
    >
      <div
        ref={spot}
        aria-hidden
        className="fixed rounded-md border-2 border-accent-mid shadow-spotlight"
      />
      <div
        ref={card}
        className="fixed w-[min(22rem,calc(100vw-1.5rem))] rounded-md bg-surface p-4 shadow-float"
      >
        <div aria-live="polite">
          <p className="text-xs text-ink-3">
            {index + 1} of {steps.length}
          </p>
          <h2 id={`${id}-title`} className="mt-0.5 text-lg font-semibold">
            {step.title}
          </h2>
          <p className="mt-1 text-ink-2">{step.text}</p>
        </div>
        <div className="mt-4 flex items-center gap-2">
          {!last && (
            <Button tone="quiet" className="-ml-3" onClick={onClose}>
              Skip tour
            </Button>
          )}
          <span className="flex-1" />
          {index > 0 && (
            <Button
              onClick={() => {
                go(index - 1);
              }}
            >
              Back
            </Button>
          )}
          <Button
            tone="primary"
            data-next
            onClick={() => {
              if (last) onClose();
              else go(index + 1);
            }}
          >
            {last ? "Finish" : "Next"}
          </Button>
        </div>
      </div>
    </dialog>
  );
}

/** Frame the target and put the card where it hides as little of it as possible. */
function place(target: HTMLElement | null, spot: HTMLElement | null, card: HTMLElement | null) {
  if (!spot || !card) return;
  const { innerWidth: width, innerHeight: height } = window;
  const box = target?.getBoundingClientRect() ?? new DOMRect(width / 2, height / 2, 0, 0);
  // The frame stays inside the window, also around a part that is larger than it.
  const within = (value: number, room: number) => Math.max(1, Math.min(value, room - 1));
  const frame = {
    left: within(box.left - PADDING, width),
    top: within(box.top - PADDING, height),
    right: within(box.right + PADDING, width),
    bottom: within(box.bottom + PADDING, height),
  };
  spot.style.left = `${frame.left}px`;
  spot.style.top = `${frame.top}px`;
  spot.style.width = `${frame.right - frame.left}px`;
  spot.style.height = `${frame.bottom - frame.top}px`;

  const { offsetWidth: cardWidth, offsetHeight: cardHeight } = card;
  const keep = (value: number, size: number, room: number) =>
    Math.max(GAP, Math.min(value, room - size - GAP));
  const away = PADDING + GAP;
  let left = (width - cardWidth) / 2;
  let top = height - cardHeight - GAP;
  if (width >= PHONE) {
    left = keep(box.left, cardWidth, width);
    if (box.bottom + away + cardHeight + GAP <= height) {
      top = box.bottom + away;
    } else if (box.top - away - cardHeight >= GAP) {
      top = box.top - away - cardHeight;
    } else if (box.left - away - cardWidth >= GAP) {
      left = box.left - away - cardWidth;
      top = keep(box.top, cardHeight, height);
    } else {
      left = width - cardWidth - 2 * GAP;
    }
  }
  card.style.left = `${left}px`;
  card.style.top = `${top}px`;
}
