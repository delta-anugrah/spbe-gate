"use client";

import { useTranslations } from "next-intl";
import { type FormEvent, useEffect, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { Select } from "@/components/inputs";
import { info, Notice, type NoticeText } from "@/components/notice";
import { mayDo } from "@/components/may-open";
import { type Company, type Document, edge, type Lane, type Vehicle } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { docPicks } from "@/lib/doc-picks";
import { useReasonText } from "@/lib/reasons";
import { useMe } from "@/lib/use-switches";

import { AddDocument } from "../../dokumen/_parts/add-document";
import type { Run } from "./run";

type DocType = "SPA" | "LO";
const laneType = (d: Document): DocType => (d.type === "SPA" ? "SPA" : "LO");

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
      title={t("manualTitle")}
      initial={{
        kind: props.type === "SPA" ? "SPA" : truck?.type === "SKID_TANK" ? "LO_SKID" : "LO",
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
        {props.number.trim() === "" ? (
          <>
            {t("docSkip")}
            <ButtonIcon name="next" />
          </>
        ) : (
          <>
            <ButtonIcon name="search" />
            {t("docCheck")}
          </>
        )}
      </button>
    </div>
  );
}

/** The open SPA/LO of the truck (every one while it is unknown), filtered by what is typed: one tap checks it. */
function DocPicks(props: {
  lane: Lane;
  type: DocType | null; // null: an SPA or an LO, a skid tank may bring either
  typed: string;
  onPick: (d: Document) => void;
}) {
  const t = useTranslations("gate");
  const docs = useTranslations("documents");
  const [lists, setLists] = useState<{ docs: Document[]; vehicles: Vehicle[] } | null>(null);
  useEffect(() => {
    // no list, no harm: the number can still be typed
    Promise.all([edge.documents(), edge.vehicles()])
      .then(([docs, vehicles]) => setLists({ docs, vehicles }))
      .catch(() => setLists(null));
  }, []);
  if (lists === null) return null;
  const v = lists.vehicles.find((x) => x.id === props.lane.vehicle?.id);
  const truck = v ? { plate: v.plate, companyCode: v.company_code } : null;
  const now = browserClock.now();
  const shown = docPicks(lists.docs, { type: props.type, typed: props.typed, truck, now });
  if (shown.length === 0) return null;
  return (
    <div className="tag-picks">
      <small className="muted">{t("docPickHint")}</small>
      <ul>
        {shown.map((d) => (
          <li key={d.id}>
            <span>
              <span className="epc">{d.number}</span>
              <small>
                {docs(`typeShort.${laneType(d)}`)} · {d.company_name}
                {d.vehicle_plate ? ` · ${d.vehicle_plate}` : ""}
              </small>
            </span>
            <button type="button" className="primary" onClick={() => props.onPick(d)}>
              <ButtonIcon name="check" />
              {t("docPick")}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** "Buat dokumen manual" is offered on a document hold to who may make one. */
function mayMakeManual(lane: Lane, me: ReturnType<typeof useMe>): boolean {
  const held = lane.state === "HOLD" && lane.hold === "DOC_NOT_FOUND";
  return held && me !== null && mayDo(me, "dokumen", "buat_manual");
}

function ManualButton({ onClick, disabled }: { onClick: () => void; disabled: boolean }) {
  const t = useTranslations("gate");
  return (
    <button type="button" onClick={onClick} disabled={disabled}>
      <ButtonIcon name="plus" />
      {t("manualMake")}
    </button>
  );
}

/** The SPA/LO number the gate keeper reads off the paper: typed and checked (Periksa); typed again after a document hold. */
export function DocumentInput({ lane, laneId, run }: { lane: Lane; laneId: string; run: Run }) {
  const t = useTranslations("gate");
  const me = useMe();
  // the vehicle's usual type (a skid tank an SPA, though an LO of its own is taken too), LO before it is known, until the gate keeper picks one
  const [picked, setType] = useState<DocType | null>(null);
  const type = picked ?? (lane.vehicle?.type === "SKID_TANK" ? "SPA" : "LO");
  const [number, setNumber] = useState("");
  const [manual, setManual] = useState(false);
  const [hint, setHint] = useState<NoticeText>(null);
  const typed = number.trim();
  const offerManual = mayMakeManual(lane, me);

  const check = (kind: DocType, n: string) => run(() => edge.laneDocument(laneId, kind, n));

  async function submit(e: FormEvent) {
    e.preventDefault();
    setHint(null);
    await check(type, typed);
  }

  async function made(d: Document) {
    setManual(false);
    setHint(d.cloud_checked ? null : info(t("manualOffline")));
    await check(laneType(d), d.number); // checked again: the barrier goes on
  }

  return (
    <>
      <form className="document-input" onSubmit={(e) => void submit(e)}>
        <NumberFields type={type} number={number} onType={setType} onNumber={setNumber} />
        <DocPicks
          lane={lane}
          type={picked === null && lane.vehicle?.type === "SKID_TANK" ? null : type}
          typed={number}
          onPick={(d) => void check(laneType(d), d.number)}
        />
        <small className="muted">{t("docOptional")}</small>
        {offerManual && <ManualButton onClick={() => setManual(true)} disabled={typed === ""} />}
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
