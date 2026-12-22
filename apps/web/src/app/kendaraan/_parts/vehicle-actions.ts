"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { useModal } from "@/components/modal";
import { edge, type Vehicle } from "@/lib/api";
import { useBusy } from "@/lib/use-busy";
import type { NoticeText } from "@/components/notice";

export interface VehicleActions {
  busy: string | null;
  modal: ReactNode;
  loseTag: (v: Vehicle, epc: string) => Promise<void>;
  remove: (v: Vehicle) => Promise<void>;
}

/** Mark a vehicle's RFID tag lost, or delete the vehicle (Pasang tag is its own dialog, TagDialog). */
export function useVehicleActions(
  reload: () => Promise<void>,
  onNotice: (text: NoticeText) => void,
): VehicleActions {
  const t = useTranslations("vehicles");
  const { confirm, modal } = useModal();
  const { busy, act } = useBusy(reload, onNotice);

  return {
    busy,
    modal,
    async loseTag(v, epc) {
      const ok = await confirm({
        title: t("confirmLoseTag", { plate: v.plate }),
        message: `${epc}. ${t("loseTagHint")}`,
        confirmLabel: t("loseTag"),
        danger: true,
      });
      const done = t("tagLost", { plate: v.plate });
      if (ok) await act(v.id, () => edge.vehicleTag(v.id, epc, "DELETE"), done);
    },
    async remove(v) {
      const ok = await confirm({
        title: t("confirmRemove", { plate: v.plate }),
        message: t("removeAlsoTag"),
        confirmLabel: t("remove"),
        danger: true,
      });
      if (ok) await act(v.id, () => edge.deleteVehicle(v.id), t("removed", { plate: v.plate }));
    },
  };
}
