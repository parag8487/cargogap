import { useEffect, useId, useRef } from "react";

interface FileFieldProps {
  label: string;
  accept: string;
  file: File | null;
  onFile: (file: File | null) => void;
  hint?: string;
  error?: string | undefined;
}

export function FileField({ label, accept, file, onFile, hint, error }: FileFieldProps) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  // Without this the input keeps a file that the form let go of. Choosing the same one again would
  // then not count as a change.
  useEffect(() => {
    if (!file && input.current) input.current.value = "";
  }, [file]);

  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-xs font-medium text-ink-2">
        {label}
      </label>
      <input
        ref={input}
        id={id}
        type="file"
        accept={accept}
        aria-invalid={error ? true : undefined}
        aria-describedby={`${id}-note`}
        onChange={(event) => {
          onFile(event.target.files?.[0] ?? null);
        }}
        className="block w-full rounded-sm border border-line-strong bg-surface text-sm file:mr-3 file:h-8 file:cursor-pointer file:border-0 file:border-r file:border-line-strong file:bg-sunken file:px-3 file:font-medium file:text-ink aria-invalid:border-bad"
      />
      <p id={`${id}-note`} className={error ? "mt-1 text-xs text-bad" : "mt-1 text-xs text-ink-3"}>
        {error ?? (file ? undefined : hint)}
      </p>
    </div>
  );
}
