"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { mayOpen } from "@/components/may-open";
import type { Lane } from "@/lib/api";
import { failHint } from "@/lib/face-guide";
import { shownFlags } from "@/lib/flags";
import { useReasonText } from "@/lib/reasons";
import { useMe } from "@/lib/use-switches";

import { useAmount } from "./amount";
import { unreadTagPlate } from "./steps";

const DASH = "–";

/** One fact about the vehicle: a tile with its label over its value. */
function Item({
  label,
  className,
  wide,
  children,
}: {
  label: string;
  className?: string;
  wide?: boolean;
  children: ReactNode;
}) {
  return (
    <div className={wide ? "kv-item wide" : "kv-item"}>
      <dt>{label}</dt>
      <dd className={className}>{children}</dd>
    </div>
  );
}

function VehicleRow({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  const types = useTranslations("vehicleType");
  const flows = useTranslations("flow");
  const v = lane.vehicle;
  return (
    <>
      <div className="kv-item wide">
        <dt>{t("vehicle")}</dt>
        <dd className={v ? "vehicle-line" : undefined}>
          {v ? (
            <>
              <span className="plate small">{v.plate}</span>
              <span className={`tag vehicle-type ${v.type === "SKID_TANK" ? "info" : "alt"}`}>
                {types.has(v.type) ? types(v.type) : v.type}
              </span>
            </>
          ) : (
            t("notIdentified")
          )}
        </dd>
      </div>
      <Item label={t("flow")}>{lane.flow ? flows(lane.flow) : DASH}</Item>
    </>
  );
}

// a number that already starts with its type (SPA-2026-…) is not prefixed again
const docName = (d: { type: string; number: string }) =>
  d.number.startsWith(d.type) ? d.number : `${d.type} ${d.number}`;

function DocumentRow({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  const { hold } = useReasonText();
  const amount = useAmount();
  const d = lane.document;
  if (!lane.doc_check && !d) return null; // Setelan Gate's document check off: nothing to show
  if (d)
    return (
      <Item label={t("document")} wide>
        {t("documentLine", { document: docName(d), amount: amount(d.qty, d.uom) })}
      </Item>
    );
  // a typed number that failed the check (allowed on, or still held): shown, never linked to the visit
  const typed = lane.typed_document;
  return (
    <Item label={t("document")} className={typed ? "vehicle-line" : undefined} wide>
      {typed ? (
        <>
          <span>{docName(typed)}</span>
          <span className="tag bad">{hold(typed.code)}</span>
        </>
      ) : (
        DASH
      )}
    </Item>
  );
}

/** No matched crew: a shortcut to AMT's tab Daftarkan Wajah, for a role that may open it. */
function AddFace() {
  const t = useTranslations("gate");
  const me = useMe();
  if (!me || !mayOpen(me, { feature: "daftar-wajah" })) return null;
  return (
    <Link className="button small add-face" href="/?tab=daftar">
      <ButtonIcon name="face" />
      {t("addFace")}
    </Link>
  );
}

function CrewRow({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  const { reason, cause } = useReasonText();
  if (lane.direction !== "IN") return null;
  if (lane.crew)
    return (
      <Item label={t("crew")} wide>
        {t("crewLine", { name: lane.crew.name, code: lane.crew.code })}
      </Item>
    );
  const why = cause(failHint(lane.face?.hint, false));
  return (
    <Item label={t("crew")} className="crew-missing" wide>
      <span>
        {lane.face ? reason(lane.face.reason) : DASH}
        {why && (
          <>
            <br />
            <small className="muted">{why}</small>
          </>
        )}
      </span>
      {lane.face && <AddFace />}
    </Item>
  );
}

function FlagsRow({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  const { hold } = useReasonText();
  const flags = shownFlags(lane.flags);
  if (flags.length === 0) return null;
  return (
    <div className="kv-item wide">
      <dt>{t("notes")}</dt>
      <dd className="tags">
        {flags.map((f) => (
          <span key={f} className="tag warn">
            {hold(f)}
          </span>
        ))}
      </dd>
    </div>
  );
}

/** What the lane knows about the vehicle at it: who it is, its document, its crew, the notes so far. */
export function Details({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  return (
    <dl className="kv-tiles">
      <VehicleRow lane={lane} />
      <Item label={t("plateRead")}>
        {/* never said that the tag gave the plate (Abel 2026-12-23) */}
        {lane.plate ?? unreadTagPlate(lane) ?? DASH}
      </Item>
      <Item label={t("rfid")} className="epc" wide>
        {lane.rfid_epc ?? DASH}
      </Item>
      <DocumentRow lane={lane} />
      <CrewRow lane={lane} />
      <FlagsRow lane={lane} />
    </dl>
  );
}
