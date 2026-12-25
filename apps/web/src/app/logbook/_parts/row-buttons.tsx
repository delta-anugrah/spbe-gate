"use client";

import { useTranslations } from "next-intl";

/** A logbook row's buttons: Riwayat, and Hapus for a Developer (absent `onDelete`: anyone else). */
export function RowButtons({ onSteps, onDelete }: { onSteps: () => void; onDelete?: () => void }) {
  const t = useTranslations("logbook");
  return (
    <td className="actions">
      <button type="button" onClick={onSteps}>
        {t("steps")}
      </button>
      {onDelete && (
        <button type="button" className="danger" onClick={onDelete}>
          {t("remove")}
        </button>
      )}
    </td>
  );
}
