import { ArrowUpRight, Bot, Ruler, UserCheck, type LucideIcon } from "lucide-react";
import { useState } from "react";

import { useLoadSample } from "../../api/queries";
import type { Capabilities } from "../../api/schema";
import { Button } from "../../components/Button";
import { ErrorNotice } from "../../components/Notice";
import { useTitle } from "../../lib/use-title";
import { NewCaseDialog } from "./NewCaseDialog";
import { WorkedExample } from "./WorkedExample";

const SOURCE = "https://github.com/parag8487/cargogap";

interface StartScreenProps {
  capabilities: Capabilities;
  onOpen: (caseId: string) => void;
  onSample: (caseId: string) => void;
}

/** What this is, for somebody who has never heard of demurrage. */
export function StartScreen({ capabilities, onOpen, onSample }: StartScreenProps) {
  useTitle();
  const loadSample = useLoadSample();
  const [creating, setCreating] = useState(false);

  return (
    <main className="flex-1">
      <div className="border-b border-line bg-surface">
        <div className="mx-auto grid max-w-6xl items-center gap-x-16 gap-y-10 px-4 py-12 sm:px-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:py-20">
          <div>
            <h1 className="max-w-md text-display font-semibold tracking-tight text-balance max-sm:text-[2rem] max-sm:leading-9">
              Who pays when an oil tanker waits?
            </h1>
            <p className="mt-5 max-w-lg text-lg text-ink-2">
              A trader hires a ship under one contract and sells its cargo under another. If
              unloading takes too long, the shipowner charges the trader for every extra day. The
              trader passes that bill to the buyer, but only as far as the sale contract allows.
            </p>
            <p className="mt-3 max-w-lg text-lg text-ink-2">
              CargoGap compares the two contracts, calculates what the trader is left to pay, and
              shows the exact sentence that causes it.
            </p>
            {capabilities.read_only ? (
              <p className="mt-6 text-ink-2">
                This instance is read-only and has no sample loaded. Ask its operator to run the
                seed command.
              </p>
            ) : (
              <>
                <div className="mt-8 flex flex-wrap items-center gap-3">
                  <Button
                    tone="primary"
                    className="h-11 px-5 text-base"
                    busy={loadSample.isPending}
                    onClick={() => {
                      loadSample.mutate(false, {
                        onSuccess: (created) => {
                          onSample(created.id);
                        },
                      });
                    }}
                  >
                    Open the sample case
                  </Button>
                  <Button
                    className="h-11 px-5 text-base"
                    onClick={() => {
                      setCreating(true);
                    }}
                  >
                    Start an empty case
                  </Button>
                </div>
                <p className="mt-3 text-sm text-ink-3">
                  The sample opens with a one-minute tour that you can skip.
                </p>
              </>
            )}
            <div className="mt-4 max-w-lg empty:hidden">
              <ErrorNotice error={loadSample.error} />
            </div>
          </div>
          <WorkedExample />
        </div>
      </div>

      <div className="mx-auto max-w-6xl space-y-14 px-4 py-14 sm:px-8">
        <WhoDoesWhat capabilities={capabilities} />
        <Words />
        <footer className="space-y-2 border-t border-line pt-6 text-sm text-ink-2">
          <p>
            An independent portfolio project. Every party, vessel and document in it is fictional.{" "}
            <a
              href={SOURCE}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-0.5 font-medium text-accent underline underline-offset-2"
            >
              Source code and tests
              <ArrowUpRight aria-hidden className="size-3.5" />
            </a>
          </p>
          <p>
            Built with Python, FastAPI, PostgreSQL, React and TypeScript. The agents use Pydantic AI
            and reach the case only through read-only MCP tools.
          </p>
          {capabilities.guest_days !== null && (
            <p>
              Only this browser can open your cases. They are deleted {capabilities.guest_days} days
              after their last change. Use made-up documents only.
            </p>
          )}
        </footer>
      </div>
      {creating && (
        <NewCaseDialog
          onClose={() => {
            setCreating(false);
          }}
          onCreated={onOpen}
        />
      )}
    </main>
  );
}

const KINDS = {
  agent: { label: "AI agent", icon: Bot },
  person: { label: "Person", icon: UserCheck },
  rules: { label: "Fixed rules", icon: Ruler },
} satisfies Record<string, { label: string; icon: LucideIcon }>;

interface Job {
  kind: keyof typeof KINDS;
  title: string;
  text: string;
}

function jobs({ live_extraction: live, model_name: model }: Capabilities): Job[] {
  return [
    {
      kind: "agent",
      title: "Read the contract",
      text: live
        ? `The reader agent, on ${model ?? "a language model"}, reads the PDF and proposes its terms, each with the paragraph it came from. Wording rules without AI can do the same for phrases they know.`
        : "The reader agent is switched off on this server. Wording rules without AI propose the terms, each with the paragraph it came from.",
    },
    {
      kind: "person",
      title: "Check the terms",
      text: "A reviewer compares each term with the original page, corrects it and approves it. A draft contract never counts.",
    },
    {
      kind: "rules",
      title: "Calculate",
      text: "Tested arithmetic works out both amounts. If something is missing, there is no figure, and the app says what it needs.",
    },
    {
      kind: "agent",
      title: "Describe the result",
      text: live
        ? "The explainer agent writes a short description. If it contains an amount that was not calculated, the text is thrown away."
        : "The explainer agent is switched off too. The app still explains every result in fixed sentences.",
    },
    {
      kind: "person",
      title: "Decide",
      text: "A reviewer accepts the risk, asks for clarification or refers the case. The decision is kept with its reason.",
    },
  ];
}

function WhoDoesWhat({ capabilities }: { capabilities: Capabilities }) {
  return (
    <section aria-labelledby="roles-heading">
      <h2 id="roles-heading" className="text-xl font-semibold">
        Who does what
      </h2>
      <p className="mt-1 max-w-2xl text-ink-2">
        AI agents only read and describe. They never calculate an amount, approve a term or make a
        decision.
      </p>
      <ol
        aria-labelledby="roles-heading"
        className="mt-6 grid gap-x-6 gap-y-8 sm:grid-cols-2 lg:grid-cols-5"
      >
        {jobs(capabilities).map(({ kind, title, text }) => {
          const { label, icon: Icon } = KINDS[kind];
          return (
            <li key={title} className="border-t-2 border-line-strong pt-3">
              <p className="flex items-center gap-1.5 text-xs font-medium text-accent">
                <Icon aria-hidden className="size-3.5" />
                {label}
              </p>
              <h3 className="mt-1.5 text-lg font-semibold">{title}</h3>
              <p className="mt-1 text-sm text-ink-2">{text}</p>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

const WORDS = [
  ["Demurrage", "The daily charge for keeping a ship waiting longer than agreed."],
  ["Charterparty", "The contract under which the trader hires the ship."],
  [
    "Notice of readiness (NOR)",
    "The ship’s message that it has arrived and is ready to unload. Both clocks count from it.",
  ],
  ["Allowed time", "The free hours for unloading. Contracts call it laytime."],
  ["Exposure", "The part of the shipowner’s charge that the buyer does not pay back."],
  ["Amendment", "A later change to a contract. It counts only once both sides have accepted it."],
] as const;

function Words() {
  return (
    <section aria-labelledby="words-heading">
      <h2 id="words-heading" className="text-xl font-semibold">
        Words you will meet
      </h2>
      <dl className="mt-4 grid gap-x-12 sm:grid-cols-2">
        {WORDS.map(([word, meaning]) => (
          <div key={word} className="border-t border-line py-3">
            <dt className="font-semibold">{word}</dt>
            <dd className="mt-0.5 text-ink-2">{meaning}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
