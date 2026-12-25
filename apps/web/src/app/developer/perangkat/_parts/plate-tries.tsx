"use client";

import { useTranslations } from "next-intl";
import { useMemo, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { DataTable } from "@/components/data-table";
import { EvidencePhoto } from "@/components/evidence-photo";
import { timeOf } from "@/lib/format";
import {
  type PlateCheck,
  tallyBy,
  triesOf,
  tryPhotoUrl,
  tryResult,
  type TryResult,
  type TryRow,
} from "@/lib/plate-checks";
import { useTable } from "@/lib/use-table";

const CLASS: Record<TryResult, string> = {
  same: "tag ok",
  different: "tag bad",
  missed: "tag",
  unknown: "tag",
};

const COLUMNS = ["time", "lane", "by", "plate", "text", "tag", "result", "photo"] as const;
const VALUE: Record<(typeof COLUMNS)[number], (r: TryRow) => string | number> = {
  time: (r) => r.ts,
  lane: (r) => r.lane,
  by: (r) => r.by,
  plate: (r) => r.plate ?? "",
  text: (r) => r.text,
  tag: (r) => r.tag ?? "",
  result: tryResult,
  photo: (r) => r.ts,
};

function TryLine({ r }: { r: TryRow }) {
  const t = useTranslations("plateChecks");
  const [photo, setPhoto] = useState(false); // on request, as for the trucks
  return (
    <tr>
      <td className="nowrap">{timeOf(r.ts)}</td>
      <td className="nowrap">{r.lane}</td>
      <td>
        {t(`by.${r.by}`)} {r.kept && <span className="muted">{t("kept")}</span>}
      </td>
      <td className="nowrap">{r.plate ?? "–"}</td>
      <td>{r.text || "–"}</td>
      <td className="nowrap">{r.tag ?? "–"}</td>
      <td>
        <span className={CLASS[tryResult(r)]}>{t(`result.${tryResult(r)}`)}</span>
      </td>
      <td>
        {photo ? (
          <EvidencePhoto src={tryPhotoUrl(r)} caption={r.plate ?? r.text} />
        ) : (
          <button type="button" className="small" onClick={() => setPhoto(true)}>
            <ButtonIcon name="photo" />
            {t("photo")}
          </button>
        )}
      </td>
    </tr>
  );
}

/** Every picture the plate read looked at that day and what each model made of it, to see where it goes wrong. */
export function PlateTries({ checks }: { checks: readonly PlateCheck[] }) {
  const t = useTranslations("plateChecks");
  const rows = useMemo(() => triesOf(checks), [checks]);
  const table = useTable(rows, {
    columns: COLUMNS,
    label: (c) => t(c === "tag" || c === "photo" ? `col.${c}` : `tryCol.${c}`),
    value: VALUE,
    text: (r) =>
      [
        r.lane,
        t(`by.${r.by}`),
        r.plate ?? "",
        r.text,
        r.tag ?? "",
        t(`result.${tryResult(r)}`),
      ].join(" "),
  });
  return (
    <>
      <p className="muted">{t("triesSubtitle")}</p>
      {(["local", "claude"] as const).map((by) => (
        <p key={by}>{t("trySummary", { by: t(`by.${by}`), ...tallyBy(rows, by) })}</p>
      ))}
      <DataTable
        title={t("triesTitle")}
        count={t("triesCount", { count: rows.length })}
        table={table}
        empty={rows.length === 0 ? t("triesEmpty") : null}
      >
        {table.rows.map((r) => (
          <TryLine key={`${r.attempt}-${r.n}`} r={r} />
        ))}
      </DataTable>
    </>
  );
}
