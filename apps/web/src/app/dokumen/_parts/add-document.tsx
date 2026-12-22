"use client";

import { useTranslations } from "next-intl";

import { FormDialog } from "@/components/form-dialog";
import { type Company, type Document, type DocumentType, edge, type Vehicle } from "@/lib/api";
import { REASON_MIN } from "@/lib/reason-min";
import { useSubmit } from "@/lib/use-submit";

import {
  type DocumentForm,
  type FormInitial,
  useDocumentForm,
  useReasonFree,
} from "./document-form";
import type { NoticeText } from "@/components/notice";
import { EmptyHint } from "@/components/empty-hint";
import { DateInput, Select } from "@/components/inputs";

// only SPA and LO are entered here; older DO/SPP/BPPK rows still list (the API keeps all five)
const TYPES: DocumentType[] = ["SPA", "LO"];

function TypeNumber({ f, types }: { f: DocumentForm; types: DocumentType[] }) {
  const t = useTranslations("documents");
  return (
    <div className="row">
      <Select
        name="type"
        aria-label={t("type")}
        value={f.type}
        onValue={(v) => f.setType(v as DocumentType)}
      >
        {types.map((id) => (
          <option key={id} value={id}>
            {t(`typeLabel.${id}`)}
          </option>
        ))}
      </Select>
      <input
        type="text"
        name="number"
        autoComplete="off"
        placeholder={t("number")}
        aria-label={t("number")}
        value={f.number}
        onChange={(e) => f.setNumber(e.target.value)}
        required
      />
    </div>
  );
}

function SkidTank({ f }: { f: DocumentForm }) {
  const t = useTranslations("documents");
  if (f.fittingVehicles.length === 0)
    return <EmptyHint text={t("noSkidTank")} href="/kendaraan" link={t("goVehicles")} />;
  return (
    <Select
      name="vehicle"
      aria-label={t("skidTank")}
      value={f.vehicle?.plate ?? ""}
      onValue={(v) => f.setPlate(v)}
    >
      {f.fittingVehicles.map((v) => (
        <option key={v.id} value={v.plate}>
          {t("skidOption", { plate: v.plate, company: v.company_name })}
        </option>
      ))}
    </Select>
  );
}

function CompanyVehicle({ f }: { f: DocumentForm }) {
  const t = useTranslations("documents");
  if (f.fittingCompanies.length === 0)
    return <EmptyHint text={t("noCompany")} href="/perusahaan" link={t("goCompanies")} />;
  return (
    <div className="row">
      <Select
        name="company"
        aria-label={t("company")}
        value={f.company}
        onValue={(v) => f.setCompanyCode(v)}
      >
        {f.fittingCompanies.map((c) => (
          <option key={c.code} value={c.code}>
            {c.name}
          </option>
        ))}
      </Select>
      <Select
        name="vehicle"
        aria-label={t("vehicle")}
        value={f.vehicle?.plate ?? ""}
        onValue={(v) => f.setPlate(v)}
      >
        <option value="">{t("allVehicles")}</option>
        {f.fittingVehicles.map((v) => (
          <option key={v.id} value={v.plate}>
            {v.plate}
          </option>
        ))}
      </Select>
    </div>
  );
}

function ProductQty({ f }: { f: DocumentForm }) {
  const t = useTranslations("documents");
  const products = useTranslations("product");
  const units = useTranslations("unit");
  const unit = units(f.product === "LPG_BULK" ? "KG" : "CYL");
  return (
    <div className="row">
      <Select
        name="product"
        aria-label={t("product")}
        value={f.product}
        disabled={f.productList.length === 1}
        onValue={(v) => f.setProduct(v)}
      >
        {f.productList.map((p) => (
          <option key={p} value={p}>
            {products(p)}
          </option>
        ))}
      </Select>
      <input
        type="number"
        name="qty"
        autoComplete="off"
        min="0"
        step="1"
        inputMode="numeric"
        placeholder={t("qtyPlaceholder", { unit })}
        aria-label={t("qtyLabel", { unit })}
        value={f.qty}
        onChange={(e) => f.setQty(e.target.value)}
      />
    </div>
  );
}

function Validity({ f }: { f: DocumentForm }) {
  const t = useTranslations("documents");
  return (
    <div className="row">
      <label className="field">
        <span className="label">{t("validFrom")}</span>
        <DateInput name="valid_from" value={f.from} onValue={f.setFrom} required />
      </label>
      <label className="field">
        <span className="label">{t("validTo")}</span>
        <DateInput name="valid_to" value={f.to} min={f.from} onValue={f.setTo} required />
      </label>
    </div>
  );
}

/** Why it is made here and not issued in the cloud: required, REASON_MIN characters or more. */
export function ReasonField({
  value,
  onChange,
  label,
  optional = false,
}: {
  value: string;
  onChange: (v: string) => void;
  label: string;
  optional?: boolean; // Daftar dari tablet on: blank is allowed for a new document
}) {
  const t = useTranslations("documents");
  return (
    <label className="field">
      <span className="label">{label}</span>
      <textarea
        name="reason"
        autoComplete="off"
        rows={2}
        minLength={REASON_MIN}
        maxLength={500}
        placeholder={t("reasonPlaceholder", { min: REASON_MIN })}
        value={value}
        onChange={(e) => onChange(e.target.value.replace(/[\r\n]+/g, " "))} // the server refuses a line break: the tablet's Enter types one
        required={!optional}
      />
    </label>
  );
}

interface AddDocumentProps {
  companies: Company[];
  vehicles: Vehicle[];
  notice: NoticeText;
  types?: DocumentType[]; // the gate offers SPA and LO only
  initial?: FormInitial;
  title?: string;
  onSaved: (d: Document) => Promise<void>;
  onError: (e: unknown) => void;
  onClose: () => void;
}

/** A new SPA or LO made by hand (the cloud issues them; this is for one it does not have), with a reason; valid for whole days in WIB. */
export function AddDocument(props: AddDocumentProps) {
  const t = useTranslations("documents");
  const f = useDocumentForm(props.companies, props.vehicles, props.initial);
  const reasonFree = useReasonFree();
  const { saving, submit } = useSubmit(props.onError);
  const save = () => submit(async () => props.onSaved(await edge.createDocument(f.body())));
  return (
    <FormDialog
      title={props.title ?? t("addTitle")}
      hint={t("addHint")}
      notice={props.notice}
      saving={saving}
      submitLabel={saving ? t("saving") : t("save")}
      canSubmit={f.ready}
      onSubmit={() => void save()}
      onClose={props.onClose}
    >
      <TypeNumber f={f} types={props.types ?? TYPES} />
      {f.spa ? <SkidTank f={f} /> : <CompanyVehicle f={f} />}
      <ProductQty f={f} />
      <Validity f={f} />
      <ReasonField
        value={f.reason}
        onChange={f.setReason}
        label={t("reason")}
        optional={reasonFree}
      />
    </FormDialog>
  );
}
