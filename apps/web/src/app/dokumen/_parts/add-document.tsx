"use client";

import { useTranslations } from "next-intl";

import { FormDialog } from "@/components/form-dialog";
import { type Company, type Document, type DocumentType, edge, type Vehicle } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

import { type DocumentForm, useDocumentForm } from "./document-form";
import type { NoticeText } from "@/components/notice";
import { DateInput, Select } from "@/components/inputs";

// only SPA and LO are entered here; older DO/SPP/BPPK rows still list (the API keeps all five)
const TYPES: DocumentType[] = ["SPA", "LO"];

function TypeNumber({ f }: { f: DocumentForm }) {
  const t = useTranslations("documents");
  return (
    <div className="row">
      <Select
        name="type"
        aria-label={t("type")}
        value={f.type}
        onValue={(v) => f.setType(v as DocumentType)}
      >
        {TYPES.map((id) => (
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
  return (
    <Select
      name="vehicle"
      aria-label={t("skidTank")}
      value={f.vehicle?.plate ?? ""}
      onValue={(v) => f.setPlate(v)}
    >
      {f.fittingVehicles.length === 0 && <option value="">{t("noSkidTank")}</option>}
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
        min="1"
        step="1"
        inputMode="numeric"
        placeholder={t("qtyPlaceholder", { unit })}
        aria-label={t("qtyLabel", { unit })}
        value={f.qty}
        onChange={(e) => f.setQty(e.target.value)}
        required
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

interface AddDocumentProps {
  companies: Company[];
  vehicles: Vehicle[];
  notice: NoticeText;
  onSaved: (d: Document) => Promise<void>;
  onError: (e: unknown) => void;
  onClose: () => void;
}

/** A new SPA or LO, valid for whole days in WIB. */
export function AddDocument(props: AddDocumentProps) {
  const t = useTranslations("documents");
  const f = useDocumentForm(props.companies, props.vehicles);
  const { saving, submit } = useSubmit(props.onError);
  const save = () => submit(async () => props.onSaved(await edge.createDocument(f.body())));
  return (
    <FormDialog
      title={t("addTitle")}
      hint={t("addHint")}
      notice={props.notice}
      saving={saving}
      submitLabel={saving ? t("saving") : t("save")}
      canSubmit={f.ready}
      onSubmit={() => void save()}
      onClose={props.onClose}
    >
      <TypeNumber f={f} />
      {f.spa ? <SkidTank f={f} /> : <CompanyVehicle f={f} />}
      <ProductQty f={f} />
      <Validity f={f} />
    </FormDialog>
  );
}
