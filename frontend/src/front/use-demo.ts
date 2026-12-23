import { useCallback, useEffect, useRef, useState } from "react";

const DEMO = "https://cargogap-production.up.railway.app";
const SAMPLE = `${DEMO}/?view=about&open=sample`;

/** One question may wait this long, because the host holds it back while the server starts. */
const ONE_TRY = 40_000;
const PAUSE = 1_500;
const GIVE_UP = 90_000;
/** The host lets the server sleep after ten quiet minutes. An older answer no longer counts. */
const FRESH = 8 * 60_000;

export type DemoState = "starting" | "awake" | "silent";

/**
 * The real application, on a free server that sleeps when nobody visits. It is woken as soon as
 * this page opens, and a click that comes too early is kept until it answers.
 */
export function useDemo(leave: (url: string) => void) {
  const [state, setState] = useState<DemoState>("starting");
  const [opening, setOpening] = useState(false);
  const wanted = useRef(false);
  const answered = useRef(0);
  const running = useRef<AbortController>(null);

  const start = useCallback(async () => {
    running.current?.abort();
    const { signal } = (running.current = new AbortController());
    const awake = await answers(signal);
    if (signal.aborted) return;
    if (awake) answered.current = Date.now();
    setState(awake ? "awake" : "silent");
    setOpening(false);
    if (awake && wanted.current) leave(SAMPLE);
    wanted.current = false;
  }, [leave]);

  useEffect(() => {
    void start();
    return () => running.current?.abort();
  }, [start]);

  function open() {
    if (state === "awake" && Date.now() - answered.current < FRESH) {
      leave(SAMPLE);
      return;
    }
    wanted.current = true;
    setOpening(true);
    if (state === "starting") return;
    setState("starting");
    void start();
  }

  return { state, opening, open };
}

async function answers(signal: AbortSignal): Promise<boolean> {
  const end = Date.now() + GIVE_UP;
  while (!signal.aborted && Date.now() < end) {
    try {
      const response = await fetch(`${DEMO}/api/health`, {
        cache: "no-store",
        signal: AbortSignal.any([signal, AbortSignal.timeout(ONE_TRY)]),
      });
      if (response.ok) return true;
    } catch {
      // Still asleep, or the host's own error page, which this page may not read.
    }
    await new Promise((resolve) => setTimeout(resolve, PAUSE));
  }
  return false;
}
