import { Brand } from "../components/Brand";
import { Button } from "../components/Button";
import { Introduction } from "../features/cases/Introduction";
import { useDemo, type DemoState } from "./use-demo";

/** The hosted demo has a model. Its name may change without a new version of this page. */
const AGENTS = { live_extraction: true, model_name: null };

const MESSAGES: Record<DemoState, string> = {
  starting:
    "The demo runs on a free server that sleeps when nobody visits. It is starting now, which can take about 20 seconds. You can keep reading.",
  awake:
    "The demo is awake. It opens with a one-minute tour that you can skip, and needs no login.",
  silent: "The demo does not answer at the moment. You can try again, or look at the source code.",
};

const visit = (url: string) => {
  window.location.assign(url);
};

/** The introduction on a host that never sleeps, while the real application wakes up. */
export function FrontPage({ leave = visit }: { leave?: (url: string) => void }) {
  const { state, opening, open } = useDemo(leave);
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex min-h-12 items-center bg-bar px-4 py-2 text-white">
        <Brand />
      </header>
      <Introduction agents={AGENTS}>
        <Button tone="primary" className="mt-8 h-11 px-5 text-base" busy={opening} onClick={open}>
          Open the sample case
        </Button>
        {/* As tall as its longest text, so that nothing moves when the demo wakes up. */}
        <p role="status" className="mt-3 min-h-15 max-w-lg text-sm text-ink-2 max-sm:min-h-20">
          {opening
            ? "Starting the demo, which can take about 20 seconds. It opens by itself."
            : MESSAGES[state]}
        </p>
      </Introduction>
    </div>
  );
}
