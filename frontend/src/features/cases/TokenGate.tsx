import { useState, type SubmitEvent } from "react";

import { setToken } from "../../api/client";
import { Button } from "../../components/Button";
import { TextField } from "../../components/fields";

/** Shown when the server runs in token mode and has not accepted this browser yet. */
interface TokenGateProps {
  /** A token was tried in this tab and the server refused it. */
  refused: boolean;
  onToken: () => void;
}

export function TokenGate({ refused, onToken }: TokenGateProps) {
  const [value, setValue] = useState("");

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setToken(value.trim());
    onToken();
  }

  return (
    <main className="mx-auto w-full max-w-sm px-4 py-16">
      <h1 className="text-lg font-semibold">CargoGap</h1>
      <p className="mt-1 mb-4 text-sm text-ink-2">
        This server needs an access token. It identifies you on every review and decision.
      </p>
      <form onSubmit={submit} className="space-y-3">
        <TextField
          label="Access token"
          type="password"
          autoComplete="off"
          value={value}
          onChange={(event) => {
            setValue(event.target.value);
          }}
          hint="Kept for this browser tab only."
          error={refused ? "The server did not accept that token." : undefined}
          required
        />
        <Button type="submit" tone="primary">
          Continue
        </Button>
      </form>
    </main>
  );
}
