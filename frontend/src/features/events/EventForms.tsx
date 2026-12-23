import { useState, type SubmitEvent } from "react";

import { ApiError } from "../../api/client";
import {
  useConfirmEvents,
  useOpenedRevision,
  useRecordEvents,
  type Attestations,
} from "../../api/queries";
import { eventTypeSchema, type CaseDetail, type EventSet, type EventType } from "../../api/schema";
import { Button } from "../../components/Button";
import { CheckField, SelectField, TextAreaField } from "../../components/fields";
import { ErrorNotice } from "../../components/Notice";
import { TimeInput } from "../../components/TimeInput";
import { toLocalTime } from "../../lib/format";
import { EVENT_LABELS } from "../../lib/labels";

const ORDER: EventType[] = [
  "idd_start",
  "idd_end",
  "nor_tendered",
  "discharge_commenced",
  "hoses_disconnected",
];
/** Every offset in use at sea or ashore, west to east. Several are not whole hours. */
const OFFSETS = [
  "-12:00 -11:00 -10:00 -09:30 -09:00 -08:00 -07:00 -06:00 -05:00 -04:00 -03:30 -03:00 -02:30",
  "-02:00 -01:00 +00:00 +01:00 +02:00 +03:00 +03:30 +04:00 +04:30 +05:00 +05:30 +05:45 +06:00",
  "+06:30 +07:00 +08:00 +08:45 +09:00 +09:30 +10:00 +10:30 +11:00 +12:00 +12:45 +13:00 +13:45",
  "+14:00",
].flatMap((line) => line.split(" "));

const UNCONFIRMED: Attestations = {
  nor_validity: "unreviewed",
  single_full_parcel: false,
  continuous_time: false,
  no_post_disconnection_delay: false,
  basis: "",
};

interface ConfirmEventsFormProps {
  detail: CaseDetail;
  proposed: EventSet;
  readOnly: boolean;
}

export function ConfirmEventsForm({ detail, proposed, readOnly }: ConfirmEventsFormProps) {
  const confirm = useConfirmEvents(detail.id);
  const revision = useOpenedRevision(detail);
  const [attestations, setAttestations] = useState(UNCONFIRMED);

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    confirm.mutate(
      { ...attestations, id: proposed.id, expected_revision: revision.expected() },
      { onError: revision.onError },
    );
  }

  return (
    <form onSubmit={submit} className="mt-3 space-y-3">
      <AttestationFields value={attestations} onChange={setAttestations} />
      <ErrorNotice error={confirm.error} />
      <Button type="submit" tone="primary" busy={confirm.isPending} disabled={readOnly}>
        Confirm events
      </Button>
    </form>
  );
}

export function ManualEventsForm({ detail, onDone }: { detail: CaseDetail; onDone: () => void }) {
  const record = useRecordEvents(detail.id);
  const revision = useOpenedRevision(detail);
  // The set the times below came from, even if another one is confirmed in the meantime.
  const [source] = useState(detail.events.confirmed);
  const [offset, setOffset] = useState("+00:00");
  // Kept as instants, so that choosing another offset changes how they are shown and nothing else.
  const [instants, setInstants] = useState<Partial<Record<EventType, string | null>>>(() =>
    Object.fromEntries((source?.events ?? []).map((event) => [event.event, event.occurred_at])),
  );
  const [attestations, setAttestations] = useState<Attestations>(UNCONFIRMED);
  const problems = record.error instanceof ApiError ? record.error.fields : [];

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const events: Partial<Record<EventType, string>> = {};
    for (const type of eventTypeSchema.options) {
      const instant = instants[type];
      if (instant) events[type] = `${toLocalTime(instant, offset)}${seconds(instant)}${offset}`;
    }
    record.mutate(
      {
        ...attestations,
        expected_revision: revision.expected(),
        // A set for the wrong cargo stays one. Correcting its times must not hide that.
        cargo_ref: source?.cargo_ref ?? detail.cargo_ref,
        discharge_port: source?.discharge_port ?? detail.discharge_port,
        events,
      },
      { onSuccess: onDone, onError: revision.onError },
    );
  }

  return (
    <form onSubmit={submit} className="mt-3 space-y-3 rounded-sm border border-line-strong p-3">
      <h3 className="text-sm font-semibold">
        {source ? `Correct version ${source.version_no}` : "Enter port events"}
      </h3>
      <div className="max-w-xs">
        <SelectField
          label="Times are in"
          value={offset}
          hint="Choose this first. Changing it rewrites the times below so that every event stays at the same moment."
          onChange={(event) => {
            setOffset(event.target.value);
          }}
        >
          {OFFSETS.map((value) => (
            <option key={value} value={value}>
              UTC{value === "+00:00" ? "" : value}
            </option>
          ))}
        </SelectField>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {ORDER.map((type) => {
          const instant = instants[type];
          return (
            <TimeInput
              key={type}
              label={EVENT_LABELS[type]}
              value={instant ? toLocalTime(instant, offset) : null}
              hint="YYYY-MM-DD HH:MM"
              error={problems.find((problem) => problem.field === type)?.message}
              onChange={(value) => {
                setInstants({ ...instants, [type]: value && `${value}${offset}` });
              }}
            />
          );
        })}
      </div>
      <AttestationFields value={attestations} onChange={setAttestations} />
      <ErrorNotice error={record.error} />
      <div className="flex gap-2">
        <Button type="submit" tone="primary" busy={record.isPending}>
          Save as a new version
        </Button>
        <Button onClick={onDone}>Cancel</Button>
      </div>
    </form>
  );
}

/** The boxes show minutes. An event recorded to the second keeps its seconds unless it is retyped. */
function seconds(instant: string): string {
  const text = new Date(instant).toISOString().slice(16, 19);
  return text === ":00" ? "" : text;
}

interface AttestationFieldsProps {
  value: Attestations;
  onChange: (value: Attestations) => void;
}

function AttestationFields({ value, onChange }: AttestationFieldsProps) {
  return (
    <fieldset className="space-y-2">
      <legend className="mb-1 text-sm font-medium">
        What you confirm. The calculation needs all of it.
      </legend>
      <div className="max-w-xs">
        <SelectField
          label="Notice of readiness"
          value={value.nor_validity}
          onChange={(event) => {
            onChange({
              ...value,
              nor_validity: event.target.value as Attestations["nor_validity"],
            });
          }}
        >
          <option value="unreviewed">Not checked</option>
          <option value="valid">Valid</option>
          <option value="disputed">Disputed</option>
        </SelectField>
      </div>
      <CheckField
        label="The vessel discharged one full cargo parcel"
        checked={value.single_full_parcel}
        onChange={(event) => {
          onChange({ ...value, single_full_parcel: event.target.checked });
        }}
      />
      <CheckField
        label="Time counted continuously, with no deductions"
        checked={value.continuous_time}
        onChange={(event) => {
          onChange({ ...value, continuous_time: event.target.checked });
        }}
      />
      <CheckField
        label="No delay is claimed after the hoses were disconnected"
        checked={value.no_post_disconnection_delay}
        onChange={(event) => {
          onChange({ ...value, no_post_disconnection_delay: event.target.checked });
        }}
      />
      <TextAreaField
        label="Basis"
        rows={2}
        value={value.basis}
        minLength={3}
        maxLength={2000}
        required
        hint="For example, who agreed that NOR was valid and where it is recorded."
        onChange={(event) => {
          onChange({ ...value, basis: event.target.value });
        }}
      />
    </fieldset>
  );
}
