"use client";

import { useTranslations } from "next-intl";

import { ButtonIcon } from "@/components/button-icon";

/** A logbook row's buttons: Riwayat, and Hapus for a Developer (absent `onDelete`: anyone else). */
export function RowButtons({ onSteps, onDelete }: { onSteps: () => void; onDelete?: () => void }) {
  const t = useTranslations("logbook");
  return (
    <td className="actions">
      <button type="button" onClick={onSteps}>
        <ButtonIcon name="history" />
        {t("steps")}
      </button>
      {onDelete && (
        <button type="button" className="danger" onClick={onDelete}>
          <ButtonIcon name="trash" />
          {t("remove")}
        </button>
      )}
    </td>
  );
}
