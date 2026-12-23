import { useQueryClient } from "@tanstack/react-query";
import { ScanText, Sparkle } from "lucide-react";
import { useState } from "react";

import { useExtract } from "../../api/queries";
import type { Capabilities, DocumentVersion, ExtractionRun } from "../../api/schema";
import { Button } from "../../components/Button";
import { Help } from "../../components/Help";
import { Dialog } from "../../components/Dialog";
import { ErrorNotice } from "../../components/Notice";
import { hasUnsavedTerms, termsDraftKey, type Unsaved } from "./terms-draft";

type Method = "pattern" | "model";

interface ExtractionBarProps {
  caseId: string;
  document: DocumentVersion;
  capabilities: Capabilities;
}

export function ExtractionBar({ caseId, document, capabilities }: ExtractionBarProps) {
  const extract = useExtract(caseId);
  const cache = useQueryClient();
  /** The method that waits for the reviewer to agree to lose what they typed. */
  const [asking, setAsking] = useState<Method | null>(null);
  const method = extract.isPending ? extract.variables.method : null;
  const rejected = document.status === "rejected";
  const run = document.last_run;

  function propose(chosen: Method) {
    setAsking(null);
    extract.mutate({ document_id: document.id, method: chosen });
  }

  function proposeOrAsk(chosen: Method) {
    const draft = cache.getQueryData<Unsaved>(termsDraftKey(document));
    if (hasUnsavedTerms(document, draft)) setAsking(chosen);
    else propose(chosen);
  }

  return (
    <section aria-labelledby="propose-heading" className="space-y-2 p-4">
      <div className="flex items-center gap-1">
        <h2 id="propose-heading" className="text-base font-semibold">
          Propose terms
        </h2>
        <Help topic="propose" />
      </div>
      <p className="text-sm text-ink-2">
        A proposal fills in the form below with cited paragraphs. Nothing counts until you approve
        it. You can also fill in the form yourself.
      </p>
      <div className="flex flex-wrap gap-2">
        <Button
          icon={ScanText}
          busy={method === "pattern"}
          disabled={extract.isPending || rejected || capabilities.read_only}
          onClick={() => {
            proposeOrAsk("pattern");
          }}
        >
          Match known wording
        </Button>
        <Button
          icon={Sparkle}
          busy={method === "model"}
          disabled={
            !capabilities.live_extraction || extract.isPending || rejected || capabilities.read_only
          }
          onClick={() => {
            proposeOrAsk("model");
          }}
        >
          {method === "model" ? "Agent is reading" : "Ask the reader agent"}
        </Button>
      </div>
      {capabilities.live_extraction && (
        <p className="text-xs text-ink-3">
          The reader agent sends the document&rsquo;s text to {capabilities.model_name}.
        </p>
      )}
      {!capabilities.live_extraction && (
        <p className="text-xs text-ink-3">
          No model is configured on this server, so only wording rules and manual entry are
          available.
        </p>
      )}
      <ErrorNotice error={extract.error} />
      {run && !extract.isPending && <RunSummary run={run} />}
      {asking && (
        <Dialog
          title="Replace what you typed?"
          onClose={() => {
            setAsking(null);
          }}
        >
          <p className="text-sm text-ink-2">
            The terms form has changes you have not approved. A new proposal fills in the form again
            and removes them.
          </p>
          <div className="mt-3 flex flex-wrap justify-end gap-2">
            <Button
              onClick={() => {
                setAsking(null);
              }}
            >
              Keep my entries
            </Button>
            <Button
              tone="danger"
              onClick={() => {
                propose(asking);
              }}
            >
              Replace them
            </Button>
          </div>
        </Dialog>
      )}
    </section>
  );
}

function RunSummary({ run }: { run: ExtractionRun }) {
  const source =
    run.method === "model" ? `Model ${run.model_name ?? "unknown"}` : "Wording rules, no model";
  const seconds = run.elapsed_ms === null ? null : (run.elapsed_ms / 1000).toFixed(1);
  const tokens = (run.input_tokens ?? 0) + (run.output_tokens ?? 0);
  return (
    <details className="text-xs text-ink-2">
      <summary className="w-fit">
        Last proposal: {source}, {run.status}
        {seconds !== null && ` in ${seconds} s`}
      </summary>
      <div className="mt-1 space-y-1 border-l border-line pl-3">
        {run.error_message && <p>{run.error_message}</p>}
        {tokens > 0 && (
          <p>
            {run.input_tokens} input and {run.output_tokens} output tokens
          </p>
        )}
        {run.tool_trace.length > 0 && (
          <p>
            Tools called:{" "}
            {run.tool_trace.map((call) => `${call.tool}${call.ok ? "" : " (failed)"}`).join(", ")}
          </p>
        )}
        {run.notes.map((note) => (
          <p key={note} className="text-warn">
            {note}
          </p>
        ))}
        <p>Schema {run.schema_version}</p>
      </div>
    </details>
  );
}
