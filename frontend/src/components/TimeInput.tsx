import { useId, useState } from "react";

import { parseLocalTime } from "../lib/format";

interface TimeInputProps {
  label: string;
  /** "2030-01-10T12:00", or null when there is no time. */
  value: string | null;
  onChange: (value: string | null) => void;
  hideLabel?: boolean;
  error?: string | undefined;
}

/** A date and time in ISO order. What is typed takes effect on Enter or when the field is left. */
export function TimeInput({ label, value, onChange, hideLabel = false, error }: TimeInputProps) {
  const id = useId();
  const shown = value?.replace("T", " ") ?? "";
  const [text, setText] = useState(shown);
  const [source, setSource] = useState(shown);
  const [malformed, setMalformed] = useState(false);
  if (source !== shown) {
    // The value changed elsewhere, for example by a reset, so the typed text no longer applies.
    setSource(shown);
    setText(shown);
    setMalformed(false);
  }

  function commit() {
    const parsed = text.trim() === "" ? null : parseLocalTime(text);
    const invalid = parsed === null && text.trim() !== "";
    setMalformed(invalid);
    if (!invalid && parsed !== value) onChange(parsed);
  }

  const problem = malformed ? "Type it as 2030-01-10 12:00." : error;
  return (
    <div className="min-w-0 flex-1">
      <label
        htmlFor={id}
        className={hideLabel ? "sr-only" : "mb-1 block text-xs font-medium text-ink-2"}
      >
        {label}
      </label>
      <input
        id={id}
        type="text"
        inputMode="numeric"
        placeholder="YYYY-MM-DD HH:MM"
        autoComplete="off"
        spellCheck={false}
        value={text}
        aria-invalid={problem ? true : undefined}
        aria-describedby={problem ? `${id}-problem` : undefined}
        onChange={(event) => {
          setText(event.target.value);
        }}
        onBlur={commit}
        onKeyDown={(event) => {
          if (event.key !== "Enter") return;
          event.preventDefault();
          commit();
        }}
        className="h-8 w-full rounded-sm border border-line-strong bg-surface px-2 text-sm placeholder:text-ink-3 hover:border-ink-3 aria-invalid:border-bad"
      />
      {problem && (
        <p id={`${id}-problem`} className="mt-1 text-xs text-bad">
          {problem}
        </p>
      )}
    </div>
  );
}
