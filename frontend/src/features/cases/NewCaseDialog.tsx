import type { SubmitEvent } from "react";

import { ApiError } from "../../api/client";
import { useCreateCase, type NewCase } from "../../api/queries";
import { Button } from "../../components/Button";
import { Dialog } from "../../components/Dialog";
import { TextField } from "../../components/fields";
import { ErrorNotice } from "../../components/Notice";

const FIELDS: { name: keyof NewCase; label: string; hint?: string; maxLength: number }[] = [
  { name: "label", label: "Case name", maxLength: 80 },
  {
    name: "cargo_ref",
    label: "Cargo reference",
    hint: "Every agreement and port record must state this reference.",
    maxLength: 40,
  },
  { name: "vessel", label: "Vessel", maxLength: 80 },
  { name: "discharge_port", label: "Discharge port", maxLength: 80 },
  { name: "commodity", label: "Commodity", maxLength: 80 },
];

interface NewCaseDialogProps {
  onClose: () => void;
  onCreated: (caseId: string) => void;
}

export function NewCaseDialog({ onClose, onCreated }: NewCaseDialogProps) {
  const create = useCreateCase();
  const problems = create.error instanceof ApiError ? create.error.fields : [];

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const text = (name: keyof NewCase) => {
      const value = data.get(name);
      return typeof value === "string" ? value : "";
    };
    create.mutate(
      {
        label: text("label"),
        cargo_ref: text("cargo_ref"),
        vessel: text("vessel"),
        discharge_port: text("discharge_port"),
        commodity: text("commodity"),
      },
      {
        onSuccess: (created) => {
          onClose();
          onCreated(created.id);
        },
      },
    );
  }

  return (
    <Dialog title="New cargo case" onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        {FIELDS.map((field) => (
          <TextField
            key={field.name}
            name={field.name}
            label={field.label}
            hint={field.hint}
            maxLength={field.maxLength}
            error={problems.find((problem) => problem.field === field.name)?.message}
            required
          />
        ))}
        <ErrorNotice error={create.error} />
        <div className="flex justify-end gap-2 pt-1">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" tone="primary" busy={create.isPending}>
            Create case
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
