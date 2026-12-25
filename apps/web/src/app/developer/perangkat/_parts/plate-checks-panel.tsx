"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { DataTable } from "@/components/data-table";
import { EvidencePhoto, lanePhotoUrl } from "@/components/evidence-photo";
import { DateInput } from "@/components/inputs";
import { Notice, type NoticeText } from "@/components/notice";
import { todayWib } from "@/lib/clock";
import { timeOf } from "@/lib/format";
import {
  type PlateCheck,
  plateChecks,
  type PlateResult,
  resultOf,
  tally,
} from "@/lib/plate-checks";
import { useReasonText } from "@/lib/reasons";
import { useTable } from "@/lib/use-table";

import { PlateTries } from "./plate-tries";

const CLASS: Record<PlateResult, string> = { same: "tag ok", different: "tag bad", missed: "tag" };

const COLUMNS = ["time", "lane", "tag", "camera", "result", "photo"] as const;
const VALUE: Record<(typeof COLUMNS)[number], (c: PlateCheck) => string | number> = {
  time: (c) => c.ts,
  lane: (c) => c.lane,
  tag: (c) => c.tag ?? "",
  camera: (c) => c.camera ?? "",
  result: (c) => resultOf(c),
  photo: (c) => c.ts,
};

function CheckRow({ c }: { c: PlateCheck }) {
  const t = useTranslations("plateChecks");
  const [photo, setPhoto] = useState(false); // on request: a day of photos would fill the line
  return (
    <tr>
      <td className="nowrap">{timeOf(c.ts)}</td>
      <td className="nowrap">{c.lane}</td>
      <td className="nowrap">{c.tag}</td>
      <td className="nowrap">
        {c.camera ?? "–"} {c.claude && <span className="muted">{t("backup")}</span>}
      </td>
      <td>
        <span className={CLASS[resultOf(c)]}>{t(`result.${resultOf(c)}`)}</span>
      </td>
      <td>
        {photo ? (
          <EvidencePhoto src={lanePhotoUrl(c.lane, c.attempt, "plate")} caption={c.tag ?? ""} />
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

/** The day's checks, asked again on reload(). */
function useChecks(day: string) {
  const { errorNotice } = useReasonText();
  const [checks, setChecks] = useState<PlateCheck[]>([]);
  const [notice, setNotice] = useState<NoticeText>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let active = true;
    plateChecks(day)
      .then((c) => {
        if (!active) return;
        setChecks(c);
        setNotice(null);
      })
      .catch((e: unknown) => active && setNotice(errorNotice(e)));
    return () => {
      active = false;
    };
  }, [day, version, errorNotice]);
  return { checks, notice, reload: useCallback(() => setVersion((n) => n + 1), []) };
}

/** Perangkat's tab Cek Kamera Plat (Developer only): the plate camera's reads beside the tags' plates, a day at a time. */
export function PlateChecksPanel() {
  const t = useTranslations("plateChecks");
  const [day, setDay] = useState(() => todayWib());
  const { checks, notice, reload } = useChecks(day);
  const trucks = useMemo(() => checks.filter((c) => c.tag !== null), [checks]);
  const table = useTable(trucks, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (c) => [c.lane, c.tag ?? "", c.camera ?? "", t(`result.${resultOf(c)}`)].join(" "),
  });
  return (
    <>
      <Notice text={notice} />
      <p className="muted">{t("subtitle")}</p>
      <p>{t("summary", tally(trucks))}</p>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: trucks.length })}
        table={table}
        tools={
          <>
            <DateInput name="day" aria-label={t("day")} value={day} onValue={setDay} required />
            <button onClick={reload}>
              <ButtonIcon name="refresh" />
              {t("reload")}
            </button>
          </>
        }
        empty={trucks.length === 0 ? t("empty") : null}
      >
        {table.rows.map((c) => (
          <CheckRow key={c.id} c={c} />
        ))}
      </DataTable>
      <PlateTries checks={checks} />
    </>
  );
}
