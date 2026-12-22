"use client";

import { useTranslations } from "next-intl";

import { ExpiryTag } from "@/components/expiry-tag";
import { StrengthBadge } from "@/components/rfid-reads";
import { useSideLabel } from "@/components/tag-side";
import type { Vehicle } from "@/lib/api";

import { type Detected, sideOf } from "./standby";
import { useWhere } from "./use-standby";

/** A registered tag's vehicle: plate, company, type, status, KIR and the side this tag is on. */
function Owner({ d, owner }: { d: Detected; owner: Vehicle }) {
  const t = useTranslations("vehicles");
  const types = useTranslations("vehicleType");
  const side = useSideLabel();
  const blocked = owner.status !== "ACTIVE";
  return (
    <span className="tag-owner">
      <span className="plate small">{owner.plate}</span>
      <span>
        {owner.company_name} · {types(owner.type)} · <b>{side(sideOf(d))}</b>
      </span>
      <span className={`tag ${blocked ? "bad" : "ok"}`}>
        {blocked ? t("blocked") : t("statusActive")}
      </span>
      <ExpiryTag
        until={owner.kir_valid_until}
        missing={t("noKir")}
        valid={(day) => t("kirUntil", { day })}
        expired={(day) => t("kirExpired", { day })}
      />
    </span>
  );
}

/** Tag terbaca: every tag the readers read now, live, whether or not a vehicle is picked, with whose it is. */
export function SeenTags({ tags }: { tags: Detected[] }) {
  const t = useTranslations("rfidRegister");
  const where = useWhere();
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("seenTitle")}</h2>
      </div>
      {tags.length === 0 ? (
        <p className="hint">{t("seenEmpty")}</p>
      ) : (
        <ul className="modal-list" aria-label={t("seenTitle")}>
          {tags.map((d) => (
            <li key={d.epc}>
              <span className="epc">{d.epc}</span> · {where(d)} ·{" "}
              <StrengthBadge strength={d.strength} rssi={d.rssi} />
              <div>
                {d.owner ? (
                  <Owner d={d} owner={d.owner} />
                ) : (
                  <span className="tag warn">{t("seenUnknown")}</span>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
