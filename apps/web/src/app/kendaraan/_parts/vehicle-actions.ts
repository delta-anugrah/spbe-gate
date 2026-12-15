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
  changeTag: (v: Vehicle, replacing: boolean) => Promise<void>;
  loseTag: (v: Vehicle) => Promise<void>;
  remove: (v: Vehicle) => Promise<void>;
}

/** Set or change a vehicle's RFID tag (a desk reader types into the modal), mark it lost, or delete the vehicle. */
export function useVehicleActions(
  reload: () => Promise<void>,
  onNotice: (text: NoticeText) => void,
): VehicleActions {
  const t = useTranslations("vehicles");
  const { confirm, prompt, modal } = useModal();
  const { busy, act } = useBusy(reload, onNotice);

  return {
    busy,
    modal,
    async changeTag(v, replacing) {
      // a desk RFID reader in keyboard mode types the code into the field; its Enter saves
      const epc = await prompt({
        title: replacing
          ? t("tagTitleChange", { plate: v.plate })
          : t("tagTitleSet", { plate: v.plate }),
        message: replacing ? t("tagReplaced") : undefined,
        input: { label: t("epc"), placeholder: t("epcPlaceholder") },
        confirmLabel: t("saveTag"),
      });
      if (epc)
        await act(v.id, () => edge.setVehicleTag(v.id, epc), t("tagSaved", { plate: v.plate }));
    },
    async loseTag(v) {
      const ok = await confirm({
        title: t("confirmLoseTag", { plate: v.plate }),
        message: t("loseTagHint"),
        confirmLabel: t("loseTag"),
        danger: true,
      });
      if (ok) await act(v.id, () => edge.loseVehicleTag(v.id), t("tagLost", { plate: v.plate }));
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
