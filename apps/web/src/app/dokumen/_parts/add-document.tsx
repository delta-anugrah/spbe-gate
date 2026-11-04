"use client";

import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { type Company, type Document, type DocumentType, edge, type Vehicle } from "@/lib/api";

import { type DocumentForm, useDocumentForm } from "./document-form";

const TYPES: DocumentType[] = ["SPA", "LO", "DO", "SPP", "BPPK"];

function TypeNumber({ f }: { f: DocumentForm }) {
  const t = useTranslations("documents");
  return (
    <div className="row">
      <select
        name="type"
        autoComplete="off"
        aria-label={t("type")}
        value={f.type}
        onChange={(e) => f.setType(e.target.value as DocumentType)}
      >
        {TYPES.map((id) => (
          <option key={id} value={id}>
            {t(`typeLabel.${id}`)}
          </option>
        ))}
      </select>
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
    <select
      name="vehicle"
      autoComplete="off"
      aria-label={t("skidTank")}
      value={f.vehicle?.plate ?? ""}
      onChange={(e) => f.setPlate(e.target.value)}
    >
      {f.fittingVehicles.length === 0 && <option value="">{t("noSkidTank")}</option>}
      {f.fittingVehicles.map((v) => (
        <option key={v.id} value={v.plate}>
          {t("skidOption", { plate: v.plate, company: v.company_name })}
        </option>
      ))}
    </select>
  );
}

function CompanyVehicle({ f }: { f: DocumentForm }) {
  const t = useTranslations("documents");
  return (
    <div className="row">
      <select
        name="company"
        autoComplete="off"
        aria-label={t("company")}
        value={f.company}
        onChange={(e) => f.setCompanyCode(e.target.value)}
      >
        {f.fittingCompanies.map((c) => (
          <option key={c.code} value={c.code}>
            {c.name}
          </option>
        ))}
      </select>
      <select
        name="vehicle"
        autoComplete="off"
        aria-label={t("vehicle")}
        value={f.vehicle?.plate ?? ""}
        onChange={(e) => f.setPlate(e.target.value)}
      >
        <option value="">{t("allVehicles")}</option>
        {f.fittingVehicles.map((v) => (
          <option key={v.id} value={v.plate}>
            {v.plate}
          </option>
        ))}
      </select>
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
      <select
        name="product"
        autoComplete="off"
        aria-label={t("product")}
        value={f.product}
        disabled={f.productList.length === 1}
        onChange={(e) => f.setProduct(e.target.value)}
      >
        {f.productList.map((p) => (
          <option key={p} value={p}>
            {products(p)}
          </option>
        ))}
      </select>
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
        <input
          type="date"
          name="valid_from"
          autoComplete="off"
          value={f.from}
          onChange={(e) => f.setFrom(e.target.value)}
          required
        />
      </label>
      <label className="field">
        <span className="label">{t("validTo")}</span>
        <input
          type="date"
          name="valid_to"
          autoComplete="off"
          value={f.to}
          min={f.from}
          onChange={(e) => f.setTo(e.target.value)}
          required
        />
      </label>
    </div>
  );
}

interface AddDocumentProps {
  companies: Company[];
  vehicles: Vehicle[];
  onSaved: (d: Document) => Promise<void>;
  onError: (e: unknown) => void;
}

/** A new SPA, LO, DO, SPP or BPPK, valid for whole days in WIB. */
export function AddDocument({ companies, vehicles, onSaved, onError }: AddDocumentProps) {
  const t = useTranslations("documents");
  const f = useDocumentForm(companies, vehicles);
  const [saving, setSaving] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const d = await edge.createDocument(f.body());
      f.clear();
      await onSaved(d);
    } catch (err) {
      onError(err);
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("addTitle")}</h2>
      </div>
      <p className="hint">{t("addHint")}</p>
      <form onSubmit={(e) => void submit(e)}>
        <fieldset disabled={saving}>
          <TypeNumber f={f} />
          {f.spa ? <SkidTank f={f} /> : <CompanyVehicle f={f} />}
          <ProductQty f={f} />
          <Validity f={f} />
          <button type="submit" className="primary" disabled={!f.ready}>
            {saving ? t("saving") : t("save")}
          </button>
        </fieldset>
      </form>
    </section>
  );
}
