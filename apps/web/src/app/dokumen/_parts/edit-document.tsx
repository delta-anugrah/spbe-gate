"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { DateInput, Select } from "@/components/inputs";
import type { NoticeText } from "@/components/notice";
import { type Company, type Document, type DocumentChanges, edge, type Vehicle } from "@/lib/api";
import { isClearReason } from "@/lib/reason-min";
import { useSubmit } from "@/lib/use-submit";

import { ReasonField } from "./add-document";
import { qtyOk, useSiteDays } from "./document-form";

type Days = ReturnType<typeof useSiteDays>;

/** What the dialog changed, nothing else (whole days on the site's clock): the server refuses an edit that changes nothing. */
function changesOf(
  d: Document,
  v: { company: string; plate: string; qty: string },
  days: Days,
): Omit<DocumentChanges, "reason"> {
  const out: Omit<DocumentChanges, "reason"> = {};
  if (d.type !== "SPA" && v.company !== d.company_code) out.company_code = v.company;
  if (v.plate !== (d.vehicle_plate ?? "")) out.vehicle_plate = v.plate === "" ? null : v.plate;
  if (Number(v.qty) !== d.qty) out.qty = Number(v.qty);
  const [from, to] = days.span();
  if (days.from !== days.stored.from) out.valid_from = from;
  if (days.to !== days.stored.to) out.valid_to = to;
  return out;
}

interface EditProps {
  d: Document;
  companies: Company[];
  vehicles: Vehicle[];
  notice: NoticeText;
  onSaved: (d: Document) => Promise<void>;
  onError: (e: unknown) => void;
  onClose: () => void;
}

/** The edit form's state, starting from the document as stored. */
function useEditForm(d: Document) {
  const [company, setCompany] = useState(d.company_code);
  const [plate, setPlate] = useState(d.vehicle_plate ?? "");
  const [qty, setQty] = useState(d.qty === 0 ? "" : String(d.qty)); // 0: "tanpa jumlah"
  const days = useSiteDays(d.valid_from, d.valid_to); // as stored until typed
  const [reason, setReason] = useState("");
  const changes = days.valid ? changesOf(d, { company, plate, qty }, days) : {};
  const ready = Object.keys(changes).length > 0 && qtyOk(qty) && isClearReason(reason);
  return {
    company,
    setCompany,
    plate,
    setPlate,
    qty,
    setQty,
    from: days.from,
    setFrom: days.setFrom,
    to: days.to,
    setTo: days.setTo,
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
        <Select
          name="company"
          aria-label={t("company")}
          value={f.company}
          onValue={(v) => {
            f.setCompany(v);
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
        </Select>
      )}
      <Select
        name="vehicle"
        aria-label={spa ? t("skidTank") : t("vehicle")}
        value={f.plate}
        onValue={f.setPlate}
      >
        {!spa && <option value="">{t("allVehicles")}</option>}
        {kept && <option value={f.plate}>{f.plate}</option>}
        {fitting.map((v) => (
          <option key={v.id} value={v.plate}>
            {v.plate}
          </option>
        ))}
      </Select>
    </div>
  );
}

/** How much and from when to when, whole days on the site's clock. */
function EditTerms({ f, uom }: { f: EditForm; uom: string }) {
  const t = useTranslations("documents");
  const units = useTranslations("unit");
  const unit = units.has(uom) ? units(uom) : uom;
  return (
    <>
      <label className="field">
        <span className="label">{t("qtyLabel", { unit })}</span>
        <input
          type="number"
          name="qty"
          min="0"
          step="any"
          placeholder={t("qtyPlaceholder", { unit })}
          value={f.qty}
          onChange={(e) => f.setQty(e.target.value)}
        />
      </label>
      <div className="row">
        <label className="field">
          <span className="label">{t("validFrom")}</span>
          <DateInput name="valid_from" value={f.from} onValue={f.setFrom} />
        </label>
        <label className="field">
          <span className="label">{t("validTo")}</span>
          <DateInput name="valid_to" value={f.to} min={f.from} onValue={f.setTo} />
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
      <EditTerms f={f} uom={d.uom} />
      <ReasonField value={f.reason} onChange={f.setReason} label={t("editReason")} />
    </FormDialog>
  );
}
