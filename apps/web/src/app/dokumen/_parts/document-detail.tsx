"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { InfoDialog } from "@/components/dialog";
import type { Document } from "@/lib/api";
import { amountText, DAY, dayTimeOf } from "@/lib/format";

import { DOC_TONE, docOffers, docState } from "./document-state";

/** What a row may offer, each by the role's actions (role_actions); hapus is the Developer's alone. */
export type DocActions = { ubah: boolean; batal: boolean; hapus: boolean };

/** The document's type as a pill: SPA blue, LO and the others violet. */
export function TypeTag({ d }: { d: Document }) {
  const t = useTranslations("documents");
  return (
    <span className={`tag ${d.type === "SPA" ? "info" : "alt"}`}>{t(`typeShort.${d.type}`)}</span>
  );
}

/** Where the document stands, plus a number clash with the cloud and an edit at the gate. */
export function StatusTags({ d, nowMs }: { d: Document; nowMs: number }) {
  const t = useTranslations("documents");
  const state = docState(d, nowMs);
  return (
    <>
      <span className={`tag ${DOC_TONE[state]}`}>{t(`state.${state}`)}</span>
      {d.conflict && <span className="tag bad">{t("conflict")}</span>}
      {d.gate_edited && <span className="tag warn">{t("gateEdited")}</span>}
    </>
  );
}

/** The quantity with its unit and product: "560 tabung LPG 3 kg", or "Tanpa jumlah · LPG 3 kg". */
export function useAmountLine(): (d: Document) => string {
  const t = useTranslations("documents");
  const products = useTranslations("product");
  const units = useTranslations("unit");
  return (d) =>
    t(d.qty === 0 ? "amountLineNone" : "amountLine", {
      amount: amountText(d.qty, units(d.uom), units("none")),
      product: products.has(d.product) ? products(d.product) : "-",
    });
}

/** Whose the document is: "B 4400 SME · Truk Agen", or every truck of the agent. */
export function useVehicleLine(): (d: Document) => string {
  const t = useTranslations("documents");
  const types = useTranslations("vehicleType");
  return (d) => {
    if (d.vehicle_plate === null) return t("allTrucks");
    const type = d.vehicle_type !== null && types.has(d.vehicle_type) ? types(d.vehicle_type) : "-";
    return `${d.vehicle_plate} · ${type}`;
  };
}

function Fact({ label, wide, children }: { label: string; wide?: boolean; children: ReactNode }) {
  return (
    <div className={wide ? "kv-item wide" : "kv-item"}>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

/** Every field of the document, in tiles: whose, how much, when, where from, who made it and why. */
function Facts({ d }: { d: Document }) {
  const t = useTranslations("documents");
  const vehicle = useVehicleLine();
  const amount = useAmountLine();
  const validity = {
    from: DAY.format(new Date(d.valid_from)),
    to: DAY.format(new Date(d.valid_to)),
  };
  const check = d.source === "CLOUD" ? "-" : t(d.cloud_checked ? "checked" : "notChecked");
  return (
    <dl className="kv-tiles">
      <Fact label={t("col.company")} wide>
        {d.company_name}
      </Fact>
      <Fact label={t("col.vehicle")}>{vehicle(d)}</Fact>
      <Fact label={t("col.amount")}>{amount(d)}</Fact>
      <Fact label={t("col.validity")} wide>
        {t("validityLine", validity)}
      </Fact>
      <Fact label={t("col.source")}>{t(`source.${d.source}`)}</Fact>
      <Fact label={t("col.check")}>{check}</Fact>
      <Fact label={t("col.created")}>{dayTimeOf(d.created_at)}</Fact>
      <Fact label={t("col.createdBy")}>{d.created_by_name ?? "-"}</Fact>
      <Fact label={t("col.reason")} wide>
        {d.reason ?? "-"}
      </Fact>
    </dl>
  );
}

interface DetailProps {
  d: Document;
  nowMs: number;
  can: DocActions;
  busy: boolean;
  onEdit: (d: Document) => void;
  onHistory: (d: Document) => void;
  onCancel: (d: Document) => void;
  onRemove: (d: Document) => void;
  onClose: () => void;
}

/** One document opened from its row: every field, then Riwayat, and Hapus, Batalkan and Ubah where the role and the document allow them. */
export function DocumentDetail({ d, nowMs, can, busy, ...props }: DetailProps) {
  const t = useTranslations("documents");
  const offers = docOffers(d, can);
  const actions = (
    <>
      <button type="button" onClick={() => props.onHistory(d)}>
        <ButtonIcon name="history" />
        {t("history")}
      </button>
      {can.hapus && (
        <button type="button" className="danger" disabled={busy} onClick={() => props.onRemove(d)}>
          <ButtonIcon name="trash" />
          {t("remove")}
        </button>
      )}
      {offers.cancel && (
        <button type="button" className="danger" disabled={busy} onClick={() => props.onCancel(d)}>
          <ButtonIcon name="close" />
          {t("cancel")}
        </button>
      )}
      {offers.edit && (
        <button type="button" className="primary" disabled={busy} onClick={() => props.onEdit(d)}>
          <ButtonIcon name="edit" />
          {t("edit")}
        </button>
      )}
    </>
  );
  return (
    <InfoDialog title={`${d.type} ${d.number}`} onClose={props.onClose} actions={actions} wide>
      <p className="tags detail-tags">
        <TypeTag d={d} />
        <StatusTags d={d} nowMs={nowMs} />
      </p>
      <Facts d={d} />
    </InfoDialog>
  );
}
