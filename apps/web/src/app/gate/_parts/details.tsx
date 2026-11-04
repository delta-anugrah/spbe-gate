"use client";

import { useTranslations } from "next-intl";

import type { Lane } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { useAmount } from "./amount";

const DASH = "–";

function VehicleRow({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  const types = useTranslations("vehicleType");
  const flows = useTranslations("flow");
  const v = lane.vehicle;
  return (
    <>
      <dt>{t("vehicle")}</dt>
      <dd>
        {v ? (
          <>
            <span className="plate small">{v.plate}</span>{" "}
            {types.has(v.type) ? types(v.type) : v.type}
          </>
        ) : (
          t("notIdentified")
        )}
      </dd>
      <dt>{t("flow")}</dt>
      <dd>{lane.flow ? flows(lane.flow) : DASH}</dd>
    </>
  );
}

function DocumentRow({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  const amount = useAmount();
  const d = lane.document;
  // a number that already starts with its type (SPA-2026-…) is not prefixed again
  const name = d && (d.number.startsWith(d.type) ? d.number : `${d.type} ${d.number}`);
  return (
    <>
      <dt>{t("document")}</dt>
      <dd>
        {d && name ? t("documentLine", { document: name, amount: amount(d.qty, d.uom) }) : DASH}
      </dd>
    </>
  );
}

function CrewRow({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  const { reason } = useReasonText();
  if (lane.direction !== "IN") return null;
  const face = lane.face ? reason(lane.face.reason) : DASH;
  return (
    <>
      <dt>{t("crew")}</dt>
      <dd>{lane.crew ? t("crewLine", { name: lane.crew.name, code: lane.crew.code }) : face}</dd>
    </>
  );
}

function FlagsRow({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  const { hold } = useReasonText();
  if (lane.flags.length === 0) return null;
  return (
    <>
      <dt>{t("notes")}</dt>
      <dd className="tags">
        {lane.flags.map((f) => (
          <span key={f} className="tag warn">
            {hold(f)}
          </span>
        ))}
      </dd>
    </>
  );
}

/** What the lane knows about the vehicle at it: who it is, its document, its crew, the notes so far. */
export function Details({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  return (
    <dl className="kv">
      <VehicleRow lane={lane} />
      <dt>{t("rfid")}</dt>
      <dd className="epc">{lane.rfid_epc ?? DASH}</dd>
      <dt>{t("plateRead")}</dt>
      <dd>{lane.plate ?? DASH}</dd>
      <DocumentRow lane={lane} />
      <CrewRow lane={lane} />
      <FlagsRow lane={lane} />
    </dl>
  );
}
