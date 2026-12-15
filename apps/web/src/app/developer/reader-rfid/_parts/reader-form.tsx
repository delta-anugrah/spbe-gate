"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { NumberInput, TextInput } from "@/components/inputs";
import {
  type ReaderForm,
  readerInput,
  repeatedAntennas,
  type RfidDriver,
  type RfidReader,
  rfid,
  type RfidSetup,
} from "@/lib/rfid";
import { useSubmit } from "@/lib/use-submit";

const DEFAULT_PORT = "49152"; // the gate's UHF reader in TCP Server mode
const DEFAULT_RSSI = "-65";
const ANTENNA_MAX = 16;

type Rows = ReaderForm["antennas"];
type Lanes = RfidSetup["lanes"];
type Set = (patch: Partial<ReaderForm>) => void;

const formOf = (r: RfidReader | null): ReaderForm =>
  r
    ? {
        ...r,
        port: String(r.port),
        antennas: r.antennas.map((a) => ({
          antenna: String(a.antenna),
          lane_id: a.lane_id ?? "",
          min_rssi: String(a.min_rssi),
        })),
      }
    : { name: "", driver: "uhf_tcp", host: "", port: DEFAULT_PORT, enabled: true, antennas: [] };

/** The lowest antenna number no row has yet. */
function nextAntenna(rows: Rows): string {
  const used = new Set(rows.map((r) => Number(r.antenna)));
  for (let n = 1; n <= ANTENNA_MAX; n++) if (!used.has(n)) return String(n);
  return "";
}

interface AntennaRowProps {
  row: Rows[number];
  lanes: Lanes;
  onChange: (patch: Partial<Rows[number]>) => void;
  onRemove: () => void;
}

/** One antenna: its number, the lane it serves or the registration desk, how strong a read must be. */
function AntennaRow({ row, lanes, onChange, onRemove }: AntennaRowProps) {
  const t = useTranslations("rfidReaders");
  return (
    <div className="row-tools">
      <NumberInput
        aria-label={t("antenna")}
        value={row.antenna}
        onValue={(antenna) => onChange({ antenna })}
      />
      <select
        aria-label={t("lane")}
        value={row.lane_id}
        onChange={(e) => onChange({ lane_id: e.target.value })}
      >
        <option value="">{t("desk")}</option>
        {lanes.map((l) => (
          <option key={l.id} value={l.id}>
            {l.code}
          </option>
        ))}
      </select>
      <NumberInput
        aria-label={t("minRssi")}
        value={row.min_rssi}
        onValue={(min_rssi) => onChange({ min_rssi })}
      />
      <button type="button" aria-label={t("removeAntenna", { n: row.antenna })} onClick={onRemove}>
        {t("remove")}
      </button>
    </div>
  );
}

/** The reader's antennas; a number given twice is named, and the form will not save. */
function AntennaRows({
  rows,
  lanes,
  onRows,
}: {
  rows: Rows;
  lanes: Lanes;
  onRows: (rows: Rows) => void;
}) {
  const t = useTranslations("rfidReaders");
  const twice = repeatedAntennas(rows.map((r) => ({ antenna: Number(r.antenna) })));
  const add = () =>
    onRows([...rows, { antenna: nextAntenna(rows), lane_id: "", min_rssi: DEFAULT_RSSI }]);
  return (
    <fieldset className="antennas">
      <legend>{t("antennas")}</legend>
      {rows.map((row, k) => (
        <AntennaRow
          key={k} // rows have no id: a row keeps its place while it is edited
          row={row}
          lanes={lanes}
          onChange={(patch) => onRows(rows.map((r, i) => (i === k ? { ...r, ...patch } : r)))}
          onRemove={() => onRows(rows.filter((_, i) => i !== k))}
        />
      ))}
      {twice.length > 0 && <p role="alert">{t("repeated", { list: twice.join(", ") })}</p>}
      <button type="button" onClick={add} disabled={rows.length >= ANTENNA_MAX}>
        {t("addAntenna")}
      </button>
    </fieldset>
  );
}

/** Which reader and where: name, driver, address, on or off. */
function ReaderFields({ form, set }: { form: ReaderForm; set: Set }) {
  const t = useTranslations("rfidReaders");
  return (
    <>
      <TextInput
        name="name"
        placeholder={t("namePlaceholder")}
        aria-label={t("name")}
        value={form.name}
        onValue={(name) => set({ name })}
        required
      />
      <select
        name="driver"
        aria-label={t("driver")}
        value={form.driver}
        onChange={(e) => set({ driver: e.target.value as RfidDriver })}
      >
        <option value="uhf_tcp">{t("drivers.uhf_tcp")}</option>
        <option value="sim">{t("drivers.sim")}</option>
      </select>
      <TextInput
        name="host"
        placeholder={t("host")}
        aria-label={t("host")}
        value={form.host}
        onValue={(host) => set({ host })}
      />
      <NumberInput
        name="port"
        aria-label={t("port")}
        value={form.port}
        onValue={(port) => set({ port })}
      />
      <label className="check">
        <input
          type="checkbox"
          checked={form.enabled}
          onChange={(e) => set({ enabled: e.target.checked })}
        />
        <span>{t("enabled")}</span>
      </label>
    </>
  );
}

interface ReaderFormProps {
  reader: RfidReader | null; // null: a new one
  lanes: Lanes;
  notice: string | null;
  onSaved: (reader: RfidReader) => Promise<void>;
  onError: (e: unknown) => void;
  onClose: () => void;
}

function useReaderForm({ reader, onSaved, onError }: ReaderFormProps) {
  const [form, setForm] = useState(() => formOf(reader));
  const { saving, submit } = useSubmit(onError);
  const input = readerInput(form);
  const set: Set = (patch) => setForm((f) => ({ ...f, ...patch }));
  const save = () =>
    submit(async () => {
      if (input)
        await onSaved(reader ? await rfid.update(reader.id, input) : await rfid.create(input));
    });
  return { form, set, input, saving, save };
}

/** A reader, new or edited; the edge connects it (or reconnects it) within a few seconds. */
export function ReaderFormDialog(props: ReaderFormProps) {
  const t = useTranslations("rfidReaders");
  const f = useReaderForm(props);
  return (
    <FormDialog
      title={props.reader ? t("editTitle", { code: props.reader.code }) : t("addTitle")}
      hint={t("formHint")}
      notice={props.notice}
      saving={f.saving}
      submitLabel={f.saving ? t("saving") : t("save")}
      canSubmit={f.input !== null}
      onSubmit={() => void f.save()}
      onClose={props.onClose}
    >
      <ReaderFields form={f.form} set={f.set} />
      <AntennaRows
        rows={f.form.antennas}
        lanes={props.lanes}
        onRows={(antennas) => f.set({ antennas })}
      />
    </FormDialog>
  );
}
