"use client";

import { useTranslations } from "next-intl";
import { type FormEvent, useEffect, useState } from "react";

import { Select } from "@/components/inputs";
import { info, Notice, type NoticeText } from "@/components/notice";
import { mayDo } from "@/components/views";
import { type Company, type Document, edge, type Lane, type Vehicle } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";
import { useMe } from "@/lib/use-switches";

import { AddDocument } from "../../dokumen/_parts/add-document";
import type { Run } from "./run";

type DocType = "SPA" | "LO";

/** "Buat dokumen manual": the SPA/LO the cloud does not have, prefilled with the truck and the number typed. */
function ManualDocument(props: {
  lane: Lane;
  type: DocType;
  number: string;
  onSaved: (d: Document) => Promise<void>;
  onClose: () => void;
}) {
  const t = useTranslations("gate");
  const { errorNotice } = useReasonText();
  const [lists, setLists] = useState<{ companies: Company[]; vehicles: Vehicle[] } | null>(null);
  const [notice, setNotice] = useState<NoticeText>(null);
  useEffect(() => {
    Promise.all([edge.companies(), edge.vehicles()])
      .then(([companies, vehicles]) => setLists({ companies, vehicles }))
      .catch((e: unknown) => setNotice(errorNotice(e)));
  }, [errorNotice]);
  if (lists === null) return <Notice text={notice} />;
  const truck = lists.vehicles.find((v) => v.id === props.lane.vehicle?.id);
  return (
    <AddDocument
      companies={lists.companies}
      vehicles={lists.vehicles}
      notice={notice}
      types={["SPA", "LO"]}
      title={t("manualTitle")}
      initial={{
        type: props.type,
        number: props.number,
        companyCode: truck?.company_code ?? "",
        plate: truck?.plate ?? "",
      }}
      onSaved={props.onSaved}
      onError={(e) => setNotice(errorNotice(e))}
      onClose={props.onClose}
    />
  );
}

const DOC_TYPES: DocType[] = ["SPA", "LO"];
const NUMBER_MAX = 50; // as the edge's route takes it

/** The type and number fields and Periksa. */
function NumberFields(props: {
  type: DocType;
  number: string;
  onType: (t: DocType) => void;
  onNumber: (n: string) => void;
}) {
  const t = useTranslations("gate");
  const docs = useTranslations("documents");
  return (
    <div className="doc-row">
      <Select
        name="doc_type"
        aria-label={t("docType")}
        value={props.type}
        onValue={(v) => props.onType(v as DocType)}
      >
        {DOC_TYPES.map((d) => (
          <option key={d} value={d}>
            {docs(`typeShort.${d}`)}
          </option>
        ))}
      </Select>
      <input
        type="text"
        name="doc_number"
        autoComplete="off"
        maxLength={NUMBER_MAX}
        aria-label={t("docNumber")}
        placeholder={t("docNumber")}
        value={props.number}
        onChange={(e) => props.onNumber(e.target.value)}
        autoFocus // RFID and plate just read: the gate keeper types the number next (Abel 2026-12-16)
      />
      {/* optional (Abel 2026-12-22): empty, the lane goes on without a document, nothing said */}
      <button type="submit" className="primary">
        {props.number.trim() === "" ? t("docSkip") : t("docCheck")}
      </button>
    </div>
  );
}

/** The SPA/LO number the gate keeper reads off the paper: typed and checked (Periksa); typed again after a document hold. */
export function DocumentInput({ lane, laneId, run }: { lane: Lane; laneId: string; run: Run }) {
  const t = useTranslations("gate");
  const me = useMe();
  // the vehicle's own type (a skid tank takes only an SPA), LO before it is known, until the gate keeper picks one
  const [picked, setType] = useState<DocType | null>(null);
  const type = picked ?? (lane.vehicle?.type === "SKID_TANK" ? "SPA" : "LO");
  const [number, setNumber] = useState("");
  const [manual, setManual] = useState(false);
  const [hint, setHint] = useState<NoticeText>(null);
  const typed = number.trim();
  const offerManual =
    lane.state === "HOLD" &&
    lane.hold === "DOC_NOT_FOUND" &&
    me !== null &&
    mayDo(me, "dokumen", "buat_manual");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setHint(null);
    await run(() => edge.laneDocument(laneId, type, typed));
  }

  async function made(d: Document) {
    setManual(false);
    setHint(d.cloud_checked ? null : info(t("manualOffline")));
    await run(() => edge.laneDocument(laneId, d.type === "SPA" ? "SPA" : "LO", d.number)); // checked again: the barrier goes on
  }

  return (
    <>
      <form className="document-input" onSubmit={(e) => void submit(e)}>
        <NumberFields type={type} number={number} onType={setType} onNumber={setNumber} />
        <small className="muted">{t("docOptional")}</small>
        {offerManual && (
          <button type="button" onClick={() => setManual(true)} disabled={typed === ""}>
            {t("manualMake")}
          </button>
        )}
      </form>
      <Notice text={hint} />
      {manual && (
        <ManualDocument
          lane={lane}
          type={type}
          number={typed}
          onSaved={made}
          onClose={() => setManual(false)}
        />
      )}
    </>
  );
}
