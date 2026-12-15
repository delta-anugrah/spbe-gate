"use client";

import { useTranslations } from "next-intl";
import { useEffect, useId, useState } from "react";

import { Dialog } from "@/components/dialog";
import { FormDialog } from "@/components/form-dialog";
import {
  type Company,
  type Document,
  type DocumentChanges,
  type DocumentEdit,
  edge,
  type Vehicle,
} from "@/lib/api";
import { DAY, timeOf } from "@/lib/format";
import { useReasonText } from "@/lib/reasons";
import { useSubmit } from "@/lib/use-submit";

import { ReasonField } from "./add-document";
import { clearReason } from "./document-form";

const WIB_DAY = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jakarta" }); // YYYY-MM-DD

/** What the dialog changed, nothing else: the server refuses an edit that changes nothing. */
function changesOf(
  d: Document,
  v: { company: string; plate: string; qty: string; from: string; to: string },
): Omit<DocumentChanges, "reason"> {
  const out: Omit<DocumentChanges, "reason"> = {};
  if (d.type !== "SPA" && v.company !== d.company_code) out.company_code = v.company;
  if (v.plate !== (d.vehicle_plate ?? "")) out.vehicle_plate = v.plate === "" ? null : v.plate;
  if (Number(v.qty) !== d.qty) out.qty = Number(v.qty);
  if (v.from !== WIB_DAY.format(new Date(d.valid_from)))
    out.valid_from = `${v.from}T00:00:00+07:00`;
  if (v.to !== WIB_DAY.format(new Date(d.valid_to))) out.valid_to = `${v.to}T23:59:59+07:00`;
  return out;
}

interface EditProps {
  d: Document;
  companies: Company[];
  vehicles: Vehicle[];
  notice: string | null;
  onSaved: (d: Document) => Promise<void>;
  onError: (e: unknown) => void;
  onClose: () => void;
}

/** The edit form's state, starting from the document as stored. */
function useEditForm(d: Document) {
  const [company, setCompany] = useState(d.company_code);
  const [plate, setPlate] = useState(d.vehicle_plate ?? "");
  const [qty, setQty] = useState(String(d.qty));
  const [from, setFrom] = useState(WIB_DAY.format(new Date(d.valid_from)));
  const [to, setTo] = useState(WIB_DAY.format(new Date(d.valid_to)));
  const [reason, setReason] = useState("");
  const changes = changesOf(d, { company, plate, qty, from, to });
  const ready =
    Object.keys(changes).length > 0 && Number(qty) > 0 && to >= from && clearReason(reason);
  return {
    company,
    setCompany,
    plate,
    setPlate,
    qty,
    setQty,
    from,
    setFrom,
    to,
    setTo,
    reason,
    setReason,
    changes,
    ready,
  };
}

type EditForm = ReturnType<typeof useEditForm>;

/** Whose document: an SPA its skid tank, an LO or other its company and, if one, its vehicle. */
function EditOwner(props: { d: Document; f: EditForm; companies: Company[]; vehicles: Vehicle[] }) {
  const { d, f } = props;
  const t = useTranslations("documents");
  const spa = d.type === "SPA";
  const fitting = props.vehicles.filter(
    (v) => v.status === "ACTIVE" && (spa ? v.type === "SKID_TANK" : v.company_code === f.company),
  );
  const kept = f.plate !== "" && !fitting.some((v) => v.plate === f.plate); // its own, no longer offered
  return (
    <div className="row">
      {!spa && (
        <select
          name="company"
          aria-label={t("company")}
          value={f.company}
          onChange={(e) => {
            f.setCompany(e.target.value);
            f.setPlate("");
          }}
        >
          {props.companies
            .filter((c) => d.type !== "LO" || c.kind === "AGENT")
            .map((c) => (
              <option key={c.code} value={c.code}>
                {c.name}
              </option>
            ))}
        </select>
      )}
      <select
        name="vehicle"
        aria-label={spa ? t("skidTank") : t("vehicle")}
        value={f.plate}
        onChange={(e) => f.setPlate(e.target.value)}
      >
        {!spa && <option value="">{t("allVehicles")}</option>}
        {kept && <option value={f.plate}>{f.plate}</option>}
        {fitting.map((v) => (
          <option key={v.id} value={v.plate}>
            {v.plate}
          </option>
        ))}
      </select>
    </div>
  );
}

/** How much and from when to when, whole days in WIB. */
function EditTerms({ f }: { f: EditForm }) {
  const t = useTranslations("documents");
  return (
    <>
      <input
        type="number"
        name="qty"
        min="1"
        step="any"
        aria-label={t("col.amount")}
        value={f.qty}
        onChange={(e) => f.setQty(e.target.value)}
        required
      />
      <div className="row">
        <label className="field">
          <span className="label">{t("validFrom")}</span>
          <input
            type="date"
            name="valid_from"
            value={f.from}
            onChange={(e) => f.setFrom(e.target.value)}
          />
        </label>
        <label className="field">
          <span className="label">{t("validTo")}</span>
          <input
            type="date"
            name="valid_to"
            value={f.to}
            min={f.from}
            onChange={(e) => f.setTo(e.target.value)}
          />
        </label>
      </div>
    </>
  );
}

/** Change an OPEN document (company, vehicle, quantity, validity) with a reason; type and number stay. */
export function EditDocument({ d, companies, vehicles, notice, ...props }: EditProps) {
  const t = useTranslations("documents");
  const f = useEditForm(d);
  const { saving, submit } = useSubmit(props.onError);
  const save = () =>
    submit(async () =>
      props.onSaved(await edge.editDocument(d.id, { ...f.changes, reason: f.reason.trim() })),
    );
  return (
    <FormDialog
      title={t("editTitle", { type: d.type, number: d.number })}
      hint={t("editHint")}
      notice={notice}
      saving={saving}
      submitLabel={saving ? t("saving") : t("saveEdit")}
      canSubmit={f.ready}
      onSubmit={() => void save()}
      onClose={props.onClose}
    >
      <EditOwner d={d} f={f} companies={companies} vehicles={vehicles} />
      <EditTerms f={f} />
      <ReasonField value={f.reason} onChange={f.setReason} label={t("editReason")} />
    </FormDialog>
  );
}

/** A document's edits, newest first, from the cloud and from this gate. */
export function HistoryDialog({ d, onClose }: { d: Document; onClose: () => void }) {
  const t = useTranslations("documents");
  const modal = useTranslations("modal");
  const { errorText } = useReasonText();
  const titleId = useId();
  const [entries, setEntries] = useState<DocumentEdit[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    edge
      .documentHistory(d.id)
      .then(setEntries)
      .catch((e: unknown) => setError(errorText(e)));
  }, [d.id, errorText]);
  return (
    <Dialog titleId={titleId} onClose={onClose}>
      <h2 id={titleId}>{t("historyTitle", { type: d.type, number: d.number })}</h2>
      {error && <p className="muted">{error}</p>}
      {entries?.length === 0 && <p className="muted">{t("historyEmpty")}</p>}
      <ul className="modal-list history">
        {entries?.map((e) => (
          <li key={`${e.at}-${e.by_name}`}>
            <p>
              <strong>{e.by_name}</strong> · {DAY.format(new Date(e.at))} {timeOf(e.at)}{" "}
              <span className={e.origin === "GATE" ? "tag warn" : "tag"}>
                {t(`origin.${e.origin}`)}
              </span>
            </p>
            <p className="muted">{t("historyReason", { reason: e.reason })}</p>
            <ul>
              {e.changes.map((c) => (
                <li key={c.field}>{t("historyChange", c)}</li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
      <div className="modal-actions">
        <button type="button" className="primary" onClick={onClose}>
          {modal("close")}
        </button>
      </div>
    </Dialog>
  );
}
