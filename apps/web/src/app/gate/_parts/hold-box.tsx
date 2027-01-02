"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { InfoDialog } from "@/components/dialog";
import { mayOpen } from "@/components/may-open";
import { useModal } from "@/components/modal";
import { edge, type Lane } from "@/lib/api";
import { REASON_MIN } from "@/lib/reason-min";
import { useReasonText } from "@/lib/reasons";
import { useMe } from "@/lib/use-switches";

import type { Run } from "./run";
import { holdHint, VISIT_HOLDS } from "./steps";
import { TagChoices } from "./tag-notices";

interface HoldProps {
  lane: Lane;
  hold: string;
  laneId: string;
  run: Run;
}

/** The ways out of a HOLD besides allow and reject: check the visit or the count again, or go record what is missing ("Scan ulang Face ID" sits by the cameras). */
function SecondChances({ hold, laneId, run }: Omit<HoldProps, "lane">) {
  const t = useTranslations("gate");
  return (
    <>
      {VISIT_HOLDS.includes(hold) && (
        <button onClick={() => void run(() => edge.laneRecheck(laneId))}>
          <ButtonIcon name="refresh" />
          {t("recheck")}
        </button>
      )}
      {hold === "QTY_MISMATCH" && (
        <button onClick={() => void run(() => edge.laneRecheck(laneId))}>
          <ButtonIcon name="refresh" />
          {t("recount")}
        </button>
      )}
      {(hold === "UNLOADING_INCOMPLETE" || hold === "QC_MISSING") && (
        <a className="button" href="/proses">
          {t("openProcess")}
          <ButtonIcon name="next" />
        </a>
      )}
    </>
  );
}

/** An unknown vehicle: straight to its registration, its plate filled in; Daftar Baru, or Kendaraan while the cloud keeps that shut. */
function RegisterVehicle({ plate }: { plate: string | null }) {
  const t = useTranslations("gate");
  const me = useMe();
  if (me === null) return null;
  const flow = mayOpen(me, { feature: "daftar-baru" });
  if (!flow && !mayOpen(me, { feature: "kendaraan" })) return null;
  const query = plate ? `?plat=${encodeURIComponent(plate)}` : "";
  return (
    <Link className="button" href={`${flow ? "/daftar-baru" : "/kendaraan"}${query}`}>
      <ButtonIcon name="plus" />
      {t("registerVehicle")}
    </Link>
  );
}

/** A truck whose company Pertamina set to Nonaktif: says by itself why it is held, and that it may still leave. */
function CompanyInactive({ plate }: { plate: string }) {
  const t = useTranslations("gate.companyInactive");
  const [open, setOpen] = useState(true);
  const close = () => setOpen(false);
  if (!open) return null;
  const ok = (
    <button type="button" className="primary" onClick={close}>
      <ButtonIcon name="check" />
      {t("ok")}
    </button>
  );
  return (
    <InfoDialog title={t("title")} sub={plate} onClose={close} actions={ok}>
      <p>{t("why")}</p>
      <p>{t("what")}</p>
    </InfoDialog>
  );
}

/** A HOLD: the problem in words and the gate keeper's answer, allow or reject with a reason for the logbook. */
export function HoldBox({ lane, hold, laneId, run }: HoldProps) {
  const t = useTranslations("gate");
  const { hold: holdText, cause } = useReasonText();
  const { prompt, modal } = useModal();
  const why = cause(holdHint(lane, hold));

  async function decide(action: "allow" | "reject") {
    const reason = await prompt({
      title: action === "allow" ? t("allowTitle") : t("rejectTitle"),
      message: t("decideMessage", { hold: holdText(hold) }),
      input: { label: t("reason"), placeholder: t("reasonPlaceholder"), minLength: REASON_MIN },
      confirmLabel: action === "allow" ? t("allow") : t("reject"),
      danger: action === "reject",
    });
    if (!reason) return;
    await run(() => edge.laneOverride(laneId, action, reason));
  }

  return (
    <div className="hold">
      <strong>{holdText(hold)}</strong>
      {why && <span>{why}</span>}
      {lane.tag_choices && lane.tag_choices.length > 0 && (
        <TagChoices choices={lane.tag_choices} laneId={laneId} run={run} />
      )}
      <div className="acts">
        {lane.can_allow && (
          <button className="primary" onClick={() => void decide("allow")}>
            <ButtonIcon name="check" />
            {t("allow")}
          </button>
        )}
        <SecondChances hold={hold} laneId={laneId} run={run} />
        {hold === "VEHICLE_UNKNOWN" && <RegisterVehicle plate={lane.plate} />}
        <button className="danger" onClick={() => void decide("reject")}>
          <ButtonIcon name="close" />
          {t("reject")}
        </button>
      </div>
      {hold === "COMPANY_INACTIVE" && lane.vehicle && (
        <CompanyInactive key={lane.attempt_id} plate={lane.vehicle.plate} />
      )}
      {modal}
    </div>
  );
}
